#ifndef DMG_EQ_DISCOVERY_H
#define DMG_EQ_DISCOVERY_H
#include "eq_platform.h"
#include "eq_device_profiles.h"
#define EQ_MAX_ROUTES 16
#define EQ_MAX_KEYS 32
struct eq_identity {char boot[40];u32 pid,pad;u64 ticks,bias,pool;};
struct eq_keys {u32 n;u32 key[EQ_MAX_KEYS],value[EQ_MAX_KEYS];};
struct eq_route {
 u32 session_id,mode,profile,aif_id;u64 session,graph,handle,aif,device;
 u32 media[4],device_media[4];struct eq_keys sgkv,sckv,agkv,ackv,dgkv,dckv;
};
struct eq_presence {u32 session_id,state,direction,pad;u64 session,graph;};
enum {EQ_REJECT_GRAPH=1,EQ_REJECT_DEVICE=2,EQ_REJECT_CALIBRATION=4,EQ_REJECT_AIF_KEYS=8,
 EQ_REJECT_TOPOLOGY=16,EQ_REJECT_MODE=32,EQ_REJECT_RATE=64,EQ_REJECT_CHANNELS=128,
 EQ_REJECT_FORMAT=256,EQ_REJECT_DEVICE_MEDIA=512};
/* Diagnostics only: eq_route remains unchanged because it is a journal ABI. */
struct eq_rejected_route {u32 session_id,reasons,media[4],device_media[4],profile,profile_known,stream;};
struct eq_snapshot {struct eq_identity id;u32 count,unknown_speakers,presence_count,pad;struct eq_route routes[EQ_MAX_ROUTES];struct eq_presence presence[64];struct eq_rejected_route rejected[64];};
struct eq_map {u64 lo,hi;int readable;};
struct eq_saved {u64 address;u32 length;unsigned char bytes[288];};
struct eq_reader {int fd;u32 maps_n,saved_n,read_calls,read_bytes;struct eq_map maps[4096];struct eq_saved saved[512];};
static struct eq_reader eq_memory;
static const char *eq_discovery_error;
static int fail_discovery(const char *s){eq_discovery_error=s;return 0;}
/* The audio HAL that hosts libagm. Pocket FIT Elite 0409: the AIDL HAL, whose libagm
 * (pinned by support_guard) keeps the same session, graph, AIF and device layout as
 * the kalama one, with its session pool at 0x34368 (dynamic symbol sess_pool; read on
 * the device 2026-12-09, diagnostics/pocket-fit-elite-support-20261209.md). */
static int key_equals(const struct eq_keys *k,u32 key,u32 value);
static int eq_fit(void){return eq_device==EQ_DEVICE_FITELITE0409;}
static const char *eq_hal_pid_property(void){return eq_fit()?"init.svc_debug_pid.vendor.audio-hal-aidl":"init.svc_debug_pid.vendor.audio-hal";}
static const char *eq_hal_state_property(void){return eq_fit()?"init.svc.vendor.audio-hal-aidl":"init.svc.vendor.audio-hal";}
static const char *eq_hal_command(void){return eq_fit()?"/vendor/bin/hw/audiohalservice.qti":"/vendor/bin/hw/android.hardware.audio.service_64";}
/* Pocket S2 Pro 1126: the kalama HAL names; its libagm (pinned by support_guard, a CFI
 * build with no sess_pool symbol) keeps its session pool pointer at 0x2deb8 (read on the
 * device 2026-12-14: 27 idle sessions walk with matching back pointers). */
static int eq_s2pro(void){return eq_device==EQ_DEVICE_S2PRO1126;}
static u64 eq_session_pool_offset(void){return eq_device==EQ_DEVICE_FITELITE0409?0x34368:eq_device==EQ_DEVICE_S2PRO1126?0x2deb8:0x2ac88;}
/* The speaker backend: kalama WSA codec DMA (AIF 7, one device calibration key), FIT
 * Elite secondary MI2S to its smart amplifiers (AIF 16, no device calibration key). */
static int eq_speaker_device(const char *name,u32 aif,const struct eq_keys *dg,const struct eq_keys *dc){
 if(dg->n!=1 || !key_equals(dg,0xa2000000,0xa2000001))return 0;
 if(eq_fit())return !strcmp(name,"MI2S-LPAIF-RX-SECONDARY") && aif==16 && dc->n==0;
 /* S2 Pro: the same backend name as AIF 11 with no device calibration key (read on the
  * device 2026-12-14 on a playing direct-PCM Media route; session, graph, AIF and device
  * fields all sat at the kalama offsets). */
 if(eq_s2pro())return !strcmp(name,"CODEC_DMA-LPAIF_WSA-RX-0") && aif==11 && dc->n==0;
 return !strcmp(name,"CODEC_DMA-LPAIF_WSA-RX-0") && aif==7 && dc->n==1 && key_equals(dc,0xa9000000,2);
}
static int identity_read(struct eq_identity *id){
 char pid[128]={0},path[80],cmd[256]={0},stat[2048]={0};u64 number;memset(id,0,sizeof(*id));
 if(__system_property_get(eq_hal_pid_property(),pid)<=0 || !decimal(pid,&number) || number<2 || number>999999 || !property_is(eq_hal_state_property(),"running"))return 0;id->pid=(u32)number;
 int n=read_file("/proc/sys/kernel/random/boot_id",id->boot,39);if(n!=37 || id->boot[36]!='\n')return 0;id->boot[36]=0;
 for(int i=0;i<36;i++)if(!((id->boot[i]>='0'&&id->boot[i]<='9')||(id->boot[i]>='a'&&id->boot[i]<='f')||id->boot[i]=='-'))return 0;
 snprintf(path,sizeof(path),"/proc/%u/cmdline",id->pid);n=read_file(path,cmd,sizeof(cmd)-1);if(n<1 || strcmp(cmd,eq_hal_command()))return 0;
 snprintf(path,sizeof(path),"/proc/%u/stat",id->pid);n=read_file(path,stat,sizeof(stat)-1);if(n<=0 || n>=(int)sizeof(stat)-1)return 0;stat[n]=0;char *p=strrchr(stat,')');if(!p || p[1]!=' ')return 0;p+=2;
 for(int i=0;i<19;i++){p=strchr(p,' ');if(!p)return 0;while(*p==' ')p++;}char *end=strchr(p,' ');if(!end)return 0;*end=0;return decimal(p,&id->ticks);
}
static int maps_read(struct eq_reader *m,struct eq_identity *id){
 static char text[524288];char path[80];snprintf(path,sizeof(path),"/proc/%u/maps",id->pid);int n=read_file(path,text,sizeof(text)-1);if(n<=0 || n>=(int)sizeof(text)-1)return 0;text[n]=0;m->maps_n=0;u32 zero=0,exec=0;
 for(char *p=text;*p;){char *end=strchr(p,'\n');if(!end)return 0;*end=0;u64 lo,hi,off,inode;char perm[5]={0},dev[32]={0},name[384]={0};int fields=sscanf(p,"%lx-%lx %4s %lx %31s %lu %383s",&lo,&hi,perm,&off,dev,&inode,name);if(fields<6 || lo>=hi || m->maps_n>=4096)return 0;m->maps[m->maps_n++]=(struct eq_map){lo,hi,perm[0]=='r'};
  if(fields==7 && !strcmp(name,"/vendor/lib64/libagm.so")){if(!off){id->bias=lo;zero++;}if(perm[2]=='x')exec++;}p=end+1;
 }return zero==1 && exec>0;
}
static int memory_read(struct eq_reader *m,u64 at,void *out,u32 n,int save){
 if(!at || at>0x00ffffffffffffffUL || !n || n>288 || m->read_calls++>=512 || (m->read_bytes+=n)>131072)return 0;
 int mapped=0;for(u32 i=0;i<m->maps_n;i++)if(m->maps[i].readable && at>=m->maps[i].lo && at<=m->maps[i].hi && n<=m->maps[i].hi-at)mapped=1;
 if(!mapped || pread(m->fd,out,n,(long)at)!=(ssize_t)n)return 0;
 for(u32 i=0;i<m->saved_n;i++)if(m->saved[i].address==at && m->saved[i].length==n)return !memcmp(m->saved[i].bytes,out,n);
 if(save){if(m->saved_n>=512)return 0;struct eq_saved *s=&m->saved[m->saved_n++];s->address=at;s->length=n;memcpy(s->bytes,out,n);}return 1;
}
static int keys_read(struct eq_reader *m,const unsigned char *h,u32 off,struct eq_keys *out){
 unsigned char raw[256];memset(out,0,sizeof(*out));u64 n=get64(h+off),p=pointer64(h+off+8);if(n>EQ_MAX_KEYS)return 0;if(!n)return 1;if(!p || p%8 || !memory_read(m,p,raw,(u32)n*8,1))return 0;
 /* The HAL repeats the device pair when it reconnects a running stream to its
  * device (PAL setupSessionDevice fills the vector twice). A pair that is there
  * twice says nothing new and counts once; one key with two values is refused. */
 for(u32 i=0;i<n;i++){u32 key=get32(raw+i*8),value=get32(raw+i*8+4),j=0;while(j<out->n && out->key[j]!=key)j++;if(j<out->n){if(out->value[j]!=value)return 0;continue;}out->key[out->n]=key;out->value[out->n++]=value;}
 n=out->n;
 for(u32 i=0;i<n;i++)for(u32 j=i+1;j<n;j++)if(out->key[j]<out->key[i]){u32 t=out->key[i];out->key[i]=out->key[j];out->key[j]=t;t=out->value[i];out->value[i]=out->value[j];out->value[j]=t;}return 1;
}
static int merge_keys(struct eq_keys *to,const struct eq_keys *from){for(u32 i=0;i<from->n;i++){u32 j=0;while(j<to->n && to->key[j]!=from->key[i])j++;if(j<to->n){if(to->value[j]!=from->value[i])return 0;}else{if(to->n>=32)return 0;to->key[to->n]=from->key[i];to->value[to->n++]=from->value[i];}}return 1;}
static int key_equals(const struct eq_keys *k,u32 key,u32 value){for(u32 i=0;i<k->n;i++)if(k->key[i]==key)return k->value[i]==value;return 0;}
/* Media gates. Rate domain: every target MSIIR is downstream of an MFC that
 * PAL sets to the device configuration (Session::configureMFC; ACDB tags
 * 0xc0000019 PSPD and 0xc0000011 device-PP; every MFC default is native), so
 * the filters always run at the 48 kHz speaker rate and the 48 kHz coefficient
 * tables apply whatever the stream rate is. tests/test_eq_rate_domain.py pins
 * this against both stock ACDB files. The stream side is therefore a whitelist
 * of stream shapes, not a coefficient selector: 48 or 44.1 kHz stereo, either
 * PCM S16..S32 (agm_media_format 2..5) with the unset data format every
 * observed PCM session reports, or a music decoder (6 MP3 .. 13 Vorbis) with
 * an unset, generic-compressed (5) or raw-compressed (6) data format. S8,
 * speech codecs (14+) and packetized/DSD data formats stay excluded. The
 * speaker device must be exactly 48 kHz stereo fixed-point PCM S16..S32.
 * Two Media stream types open the HAL in the stream's own shape: direct PCM
 * (PAL PCM_OFFLOAD, stream key 0xa100000f) and compressed offload (PAL
 * COMPRESSED, 0xa100000a). For those, 88.2/96/176.4/192 kHz and mono sources
 * are accepted as well. The same PAL code that sets each device-side MFC to the
 * device rate also sets it to the device channel count (Session::configureMFC,
 * pinned by tests/test_eq_rate_domain.py), and the device here must be stereo,
 * so the filters see 48 kHz stereo then too. Every other stream type opens at
 * 48 kHz stereo by policy and keeps the narrow rule. Inferred from static
 * files, not heard: no hi-res or mono route has been read on a device. */
#define EQ_STREAM_KEY 0xa1000000U
static u32 stream_key(const struct eq_keys *k){for(u32 i=0;i<k->n;i++)if(k->key[i]==EQ_STREAM_KEY)return k->value[i];return 0;}
static int stream_opens_own_shape(u32 stream){return stream==0xa100000fU || stream==0xa100000aU;}
static int source_rate_supported(u32 rate,int own_shape){
 if(rate==48000 || rate==44100)return 1;
 return own_shape && (rate==88200 || rate==96000 || rate==176400 || rate==192000);
}
static int source_channels_supported(u32 channels,int own_shape){return channels==2 || (own_shape && channels==1);}
/* The stream's calibration keys: the volume level (0xA4000000), or none at all on the
 * three stream types the app's exact-volume option can list in PAL's <config_volume>.
 * PAL then leaves the level key out and sets the gain directly
 * (PayloadBuilder::populateStreamCkv, StreamPCM::setVolume: PAL_PARAM_ID_VOLUME_USING_SET_PARAM).
 * In every speaker graph of those streams the level key calibrates only the volume
 * control module, never a filter stage (tests/test_exact_volume.py). */
static int stream_calibration_supported(const struct eq_keys *k,u32 stream){
 if(k->n==1 && k->key[0]==0xa4000000U)return 1;
 return k->n==0 && (stream==0xa100000fU || stream==0xa100000aU || stream==0xa1000011U);
}
/* An Ultra low latency stream opened on the speakers has no keys of its own at its output interface.
 * Pocket FIT Elite only (0.13.5, read on the device 2026-12-29): a running stream that Android moved
 * to the headphones and back carries the speaker's own device key there a second time and nothing
 * else; it is the same graph (the key is in the device's keys already). Every other device and every
 * other content is refused as before. */
static int ull_interface_keys_supported(const struct eq_keys *graph,const struct eq_keys *calibration){
 if(calibration->n)return 0;
 if(!graph->n)return 1;
 return eq_device==EQ_DEVICE_FITELITE0409 && graph->n==1 && graph->key[0]==0xa2000000U && graph->value[0]==0xa2000001U;
}
static const char *stream_name(u32 stream){
 switch(stream){case 0xa1000001U:return "deep_buffer";case 0xa100000fU:return "direct_pcm";case 0xa100000aU:return "compressed_offload";
  case 0xa100000eU:return "low_latency";case 0xa1000011U:return "ultra_low_latency";case 0xa1000018U:return "spatial";case 0:return "none";default:return "other";}
}
static int source_format_supported(u32 format,u32 data_format){
 if(format>=2 && format<=5)return !data_format;
 if(format>=6 && format<=13)return !data_format || data_format==5 || data_format==6;
 return 0;
}
/* Implemented by engine against the complete ACDB graph tuple whitelist. */
static int route_profile(const struct eq_keys *keys);
static int discover(struct eq_snapshot *out){
 struct eq_reader *m=&eq_memory;memset(m,0,sizeof(*m));m->fd=-1;memset(out,0,sizeof(*out));eq_discovery_error="discovery_failed";
 if(!identity_read(&out->id) || !maps_read(m,&out->id))return fail_discovery("identity_or_maps");char path[80];snprintf(path,sizeof(path),"/proc/%u/mem",out->id.pid);m->fd=open(path,O_RDONLY|O_CLOEXEC);if(m->fd<0)return fail_discovery("process_memory_unavailable");
 unsigned char raw[288],head[16];u64 seen[64]={0};u32 ids[64]={0},count=0;int ok=0;
 if(!memory_read(m,out->id.bias+eq_session_pool_offset(),raw,8,1))goto done;out->id.pool=pointer64(raw);if(!out->id.pool || out->id.pool%8 || !memory_read(m,out->id.pool,head,16,1))goto done;
 u64 at=pointer64(head),tail=pointer64(head+8),previous=out->id.pool;
 while(at!=out->id.pool){
  if(!at || at%8 || count>=63)goto done;for(u32 i=0;i<count;i++)if(seen[i]==at)goto done;
  unsigned char session[200];if(!memory_read(m,at,session,sizeof(session),1) || pointer64(session+8)!=previous)goto done;
  u32 id=get32(session+0x10),state=get32(session+0x14),direction=get32(session+0x70);for(u32 i=0;i<count;i++)if(ids[i]==id)goto done;seen[count]=at;ids[count++]=id;if(state>4 || direction>3)goto done;
  out->presence[out->presence_count++]=(struct eq_presence){id,state,direction,0,at,pointer64(session+0x68)};
  if(state==3 && direction==1){
   struct eq_route r;memset(&r,0,sizeof(r));r.session_id=id;r.session=at;r.graph=pointer64(session+0x68);r.mode=get32(session+0x74);for(int i=0;i<4;i++)r.media[i]=get32(session+0xb8+i*4);
   if(!r.graph || r.graph%8 || !memory_read(m,r.graph+0x8c,raw,28,1) || get32(raw)!=0x100)goto done;r.handle=get64(raw+4);if(!memory_read(m,r.graph+0xd8,raw,8,1) || pointer64(raw)!=at)goto done;
   if(!keys_read(m,session,0x18,&r.sgkv) || !keys_read(m,session,0x28,&r.sckv))goto done;
   u64 ah=at+0x48,aa=pointer64(session+0x48),ap=ah,atail=pointer64(session+0x50),aseen[8];u32 an=0,live=0,active=0,reasons=0,profile_known=0;int speaker=0;
   while(aa!=ah){
    if(!aa || aa%8 || an>=8)goto done;for(u32 i=0;i<an;i++)if(aseen[i]==aa)goto done;aseen[an++]=aa;unsigned char aif[104];if(!memory_read(m,aa,aif,sizeof(aif),1) || pointer64(aif+8)!=ap)goto done;u32 ast=get32(aif+0x20);if(ast>6)goto done;
    /* 0.12.14: a stream Android moves to another output keeps the output it left in this list, closed
     * (state 0), for as long as it lives (DMG, 2026-12-27: Primary game stream, USB headphones pulled).
     * A closed entry carries no sound and is not counted. Every other state still counts. */
    if(ast)live++;
    if(ast==6){active++;r.aif=aa;r.aif_id=get32(aif+0x10);r.device=pointer64(aif+0x18);char name[80];unsigned char dm[64];if(!r.device || !memory_read(m,r.device,name,80,1) || !memchr(name,0,80) || !memory_read(m,r.device+0xa8,dm,64,1) || !memory_read(m,r.device+0xf4,raw,4,1) || get32(raw)!=3)goto done;
     for(int i=0;i<4;i++)r.device_media[i]=get32(dm+i*4);if(!keys_read(m,aif,0x28,&r.agkv) || !keys_read(m,aif,0x38,&r.ackv) || !keys_read(m,dm,0x10,&r.dgkv) || !keys_read(m,dm,0x20,&r.dckv))goto done;
     struct eq_keys merged=r.sgkv;if(!merge_keys(&merged,&r.agkv) || !merge_keys(&merged,&r.dgkv))goto done;if(key_equals(&merged,0xa2000000,0xa2000001)){speaker=1;int profile=route_profile(&merged);if(profile<0)reasons|=EQ_REJECT_GRAPH;else {r.profile=(u32)profile;profile_known=1;}}
     else reasons|=EQ_REJECT_DEVICE;
     if(!eq_speaker_device(name,r.aif_id,&r.dgkv,&r.dckv))reasons|=EQ_REJECT_DEVICE;
    }ap=aa;aa=pointer64(aif);
   }if(ap!=atail)goto done;
   if(speaker){if(!stream_calibration_supported(&r.sckv,stream_key(&r.sgkv)) || (r.ackv.n && (r.ackv.n!=1 || r.ackv.key[0]!=0xd2000000)))reasons|=EQ_REJECT_CALIBRATION;
    if(eq_profile_is_ull(r.profile)){if(!ull_interface_keys_supported(&r.agkv,&r.ackv))reasons|=EQ_REJECT_AIF_KEYS;}else if(r.ackv.n!=1 || r.ackv.key[0]!=0xd2000000 || r.agkv.n!=2 || !key_equals(&r.agkv,0xa2000000,0xa2000001) || !key_equals(&r.agkv,0xac000000,0xac000002))reasons|=EQ_REJECT_AIF_KEYS;
    if(live!=1 || active!=1)reasons|=EQ_REJECT_TOPOLOGY;
    if(r.mode)reasons|=EQ_REJECT_MODE;
    /* Hi-res and mono only on a recognised Media profile of a stream type that opens in its own shape. */
    int own_shape=profile_known && eq_profile_group(r.profile)==EQ_GROUP_MEDIA && stream_opens_own_shape(stream_key(&r.sgkv));
    if(!source_rate_supported(r.media[0],own_shape))reasons|=EQ_REJECT_RATE;
    if(!source_channels_supported(r.media[1],own_shape))reasons|=EQ_REJECT_CHANNELS;
    if(!source_format_supported(r.media[2],r.media[3]))reasons|=EQ_REJECT_FORMAT;
    if(r.device_media[0]!=48000 || r.device_media[1]!=2 || r.device_media[2]<2 || r.device_media[2]>5 || r.device_media[3]!=1)reasons|=EQ_REJECT_DEVICE_MEDIA;
    if(!reasons){if(out->count>=EQ_MAX_ROUTES)goto done;out->routes[out->count++]=r;}
    else {struct eq_rejected_route *rejected=&out->rejected[out->unknown_speakers++];rejected->session_id=r.session_id;rejected->reasons=reasons;rejected->profile=r.profile;rejected->profile_known=profile_known;rejected->stream=stream_key(&r.sgkv);memcpy(rejected->media,r.media,sizeof(r.media));memcpy(rejected->device_media,r.device_media,sizeof(r.device_media));}
   }
  }previous=at;at=pointer64(session);
 }if(previous!=tail)goto done;
 for(u32 i=0;i<m->saved_n;i++)if(!memory_read(m,m->saved[i].address,raw,m->saved[i].length,0))goto done;
 struct eq_identity end;if(!identity_read(&end) || end.pid!=out->id.pid || end.ticks!=out->id.ticks || strcmp(end.boot,out->id.boot) || !maps_read(m,&end) || end.bias!=out->id.bias)goto done;ok=1;
done:close(m->fd);m->fd=-1;return ok;
}
static int same_incarnation(const struct eq_identity *a,const struct eq_route *r,const struct eq_identity *b,const struct eq_route *s){
 struct eq_route x=*r,y=*s;memset(&x.sckv,0,sizeof(x.sckv));memset(&y.sckv,0,sizeof(y.sckv));memset(&x.ackv,0,sizeof(x.ackv));memset(&y.ackv,0,sizeof(y.ackv));memset(&x.dckv,0,sizeof(x.dckv));memset(&y.dckv,0,sizeof(y.dckv));return !memcmp(a,b,sizeof(*a)) && !memcmp(&x,&y,sizeof(x));
}
/* The same stream after the HAL reconnected it to the speaker, which it does
 * when another stream changes the speaker's sample format: one incarnation in
 * everything but the device's media format. The filters are back at the
 * factory state then (read on a Pocket DMG 0708), yet nothing is taken from
 * that: a record that follows such a route is still checked against the
 * filters like any other. */
static int same_stream_reconnected(const struct eq_identity *a,const struct eq_route *r,const struct eq_identity *b,const struct eq_route *s){
 struct eq_route x=*r,y=*s;memset(x.device_media,0,sizeof(x.device_media));memset(y.device_media,0,sizeof(y.device_media));return same_incarnation(a,&x,b,&y) && !same_incarnation(a,r,b,s);
}
static int route_guard(const struct eq_identity *id,const struct eq_route *r,int cache_empty){
#ifdef DMG_EQ_TEST_TRANSPORT
 extern int eq_test_guard(const struct eq_identity *,const struct eq_route *,int);
 return eq_test_guard(id,r,cache_empty);
#else
 struct eq_snapshot fresh;if(!discover(&fresh) || memcmp(id,&fresh.id,sizeof(*id)))return 0;u32 matches=0;
 for(u32 i=0;i<fresh.count;i++)if(!memcmp(r,&fresh.routes[i],sizeof(*r)))matches++;if(matches!=1)return 0;
 if(cache_empty){char path[80];unsigned char cache[16];u64 address=r->session+0xf8;int mapped=0;for(u32 i=0;i<eq_memory.maps_n;i++)if(eq_memory.maps[i].readable && address>=eq_memory.maps[i].lo && address<=eq_memory.maps[i].hi && 16<=eq_memory.maps[i].hi-address)mapped=1;if(!mapped)return 0;snprintf(path,sizeof(path),"/proc/%u/mem",id->pid);int fd=open(path,O_RDONLY|O_CLOEXEC);if(fd<0)return 0;int ok=pread(fd,cache,16,(long)address)==16 && !get64(cache) && !get64(cache+8);close(fd);if(!ok)return 0;}return 1;
#endif
}
#endif
