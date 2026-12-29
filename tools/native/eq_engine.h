#ifndef DMG_EQ_ENGINE_H
#define DMG_EQ_ENGINE_H
#include "eq_discovery.h"
#include "eq_profiles.h"
#include "eq_coefficients.h"
#include "eq_coefficients_v2.h"
struct eq_value {u32 size;unsigned char data[908];};
struct eq_state {struct eq_value param[4];};
/* Kind1 retains the exact original five integer-dB filters and automatic
 * attenuation. Kind4 uses ten half-dB controls and explicit headroom settings.
 * Keeping both representations is required to restore live v1 journals. */
struct eq_spec {u32 kind;int gain[DMG_EQ_V2_BAND_COUNT];u32 headroom_mode;int preamp_half_db;};
_Static_assert(DMG_EQ_V2_BAND_COUNT==10 && DMG_EQ_V2_BAND_COUNT+2<=20,"ten-band MSIIR stage budget");
struct eq_plan {u32 count,index[3];struct eq_state state[4];};
typedef int (*eq_get_fn)(u32,void *,size_t);
typedef int (*eq_set_fn)(u32,void *,size_t);
struct eq_apm {u32 miid,pid,size,error;};
union eq_packet {u64 align;unsigned char data[976];};
static int eq_io_fatal;
static int route_profile(const struct eq_keys *keys){
 int evo=eq_device==EQ_DEVICE_EVO0708,smini=eq_device==EQ_DEVICE_SMINI0123,fit=eq_device==EQ_DEVICE_FITELITE0409,ace=eq_device==EQ_DEVICE_ACE0728,s2pro=eq_device==EQ_DEVICE_S2PRO1126,ds=eq_device==EQ_DEVICE_DS1226;
 const struct dmg_eq_graph_pattern *patterns=ds?ds1226_eq_graph_patterns:s2pro?s2pro1126_eq_graph_patterns:evo?dmg_eq_graph_patterns:ace?ace0728_eq_graph_patterns:smini?smini0123_eq_graph_patterns:fit?fitelite0409_eq_graph_patterns:dmg0708_eq_graph_patterns;
 u32 count=ds?DS1226_EQ_GRAPH_PATTERN_COUNT:s2pro?S2PRO1126_EQ_GRAPH_PATTERN_COUNT:evo?DMG_EQ_GRAPH_PATTERN_COUNT:ace?ACE0728_EQ_GRAPH_PATTERN_COUNT:smini?SMINI0123_EQ_GRAPH_PATTERN_COUNT:fit?FITELITE0409_EQ_GRAPH_PATTERN_COUNT:DMG0708_EQ_GRAPH_PATTERN_COUNT,base=ds?EQ_DS_PROFILE_BASE:s2pro?EQ_S2PRO_PROFILE_BASE:evo?0:ace?EQ_ACE_PROFILE_BASE:smini?EQ_SMINI_PROFILE_BASE:fit?EQ_FITELITE_PROFILE_BASE:EQ_DMG_PROFILE_BASE;
 int found=-1;for(u32 i=0;i<count;i++){const struct dmg_eq_graph_pattern *p=&patterns[i];u32 profile=base+p->profile;if(!eq_profile_allowed(profile) || keys->n!=p->keycount)continue;int ok=1;for(u32 j=0;j<p->keycount;j++)if(!key_equals(keys,p->key[j],p->value[j]))ok=0;if(ok){if(found>=0 && found!=(int)profile)return -1;found=(int)profile;}}return found;
}
static int spec_valid(const struct eq_spec *s){
 if(s->kind>4)return 0;int nonzero=0;
 if(s->kind==4){
  if(s->headroom_mode>1 || s->preamp_half_db<-48 || s->preamp_half_db>0)return 0;
  for(u32 i=0;i<DMG_EQ_V2_BAND_COUNT;i++){if(s->gain[i]<-12 || s->gain[i]>12)return 0;nonzero|=s->gain[i];}
  return nonzero || (s->headroom_mode==1 && s->preamp_half_db<0);
 }
 if(s->headroom_mode || s->preamp_half_db)return 0;
 for(u32 i=0;i<DMG_EQ_V2_BAND_COUNT;i++){if(i<5){if(s->gain[i]<-6 || s->gain[i]>6 || (s->kind!=1 && s->gain[i]))return 0;nonzero|=s->gain[i];}else if(s->gain[i])return 0;}
 return s->kind!=1 || nonzero;
}
static int value_equal(const struct eq_value *a,const struct eq_value *b){return a->size==b->size && a->size<=908 && !memcmp(a->data,b->data,a->size);}
static int state_equal(const struct eq_state *a,const struct eq_state *b){for(int i=0;i<4;i++)if(!value_equal(&a->param[i],&b->param[i]))return 0;return 1;}
static void value_set(struct eq_value *v,const void *data,u32 n){memset(v,0,sizeof(*v));v->size=n;memcpy(v->data,data,n);}
static u32 config_record(unsigned char *out,u32 lo,u32 hi,const struct dmg_eq_biquad *stages,u32 n){
 u32 len=12+22*n+2*(n&1);memset(out,0,len);put32(out,lo);put32(out+4,hi);put16(out+10,n);
 for(u32 i=0;i<n;i++){for(int j=0;j<5;j++)put32(out+12+i*20+j*4,(u32)stages[i].coeff[j]);put16(out+12+n*20+i*2,(u32)stages[i].shift);}return len;
}
static int build_state(u32 profile,const struct eq_spec *spec,struct eq_state *out){
 const struct dmg_eq_profile *p=eq_profile(profile);if(!p || !spec_valid(spec) || !eq_factory_flags_valid(eq_factory_flags))return 0;memset(out,0,sizeof(*out));for(int i=0;i<4;i++)value_set(&out->param[i],p->baseline[i],p->baseline_size[i]);
 /* FIT Elite: bit 8 is the Primary bass cut; its ULL stages have no factory stage to bypass. */
 int fit_ull=profile==EQ_FITELITE_ULL1_PROFILE || profile==EQ_FITELITE_ULL2_PROFILE;
 int bass_bypass=eq_profile_is_ull(profile) && !fit_ull && (eq_factory_flags&EQ_FACTORY_ULL_BASS_BYPASS);
 /* The pregain of the selected factory calibration, which is never written. */
 const unsigned char *pregain=eq_baseline_pregain(profile);if(!pregain)return 0;value_set(&out->param[2],pregain,p->baseline_size[2]);
 /* The ACE's ULL bass shelf has its own coefficients, so its bypass payload is its own. */
 if(bass_bypass){if(eq_device==EQ_DEVICE_ACE0728)value_set(&out->param[3],eq_factory_ace_ull_bypass_config,sizeof(eq_factory_ace_ull_bypass_config));else value_set(&out->param[3],eq_factory_ull_bypass_config,sizeof(eq_factory_ull_bypass_config));}
 /* S mini Primary: the ULL bass flag also loads its bass cut as one unity stage. */
 int smini_primary=profile==EQ_SMINI_PRIMARY_PROFILE || profile==EQ_FITELITE_PRIMARY_PROFILE || profile==EQ_S2PRO_PRIMARY_PROFILE;
 /* S2 Pro Primary: its one factory stage (a bass shelf) is loaded as the same unity stage. */
 if((profile==EQ_SMINI_PRIMARY_PROFILE || profile==EQ_S2PRO_PRIMARY_PROFILE) && (eq_factory_flags&EQ_FACTORY_ULL_BASS_BYPASS))value_set(&out->param[3],eq_factory_smini_primary_bypass_config,sizeof(eq_factory_smini_primary_bypass_config));
 /* FIT Elite Primary: the bass cut flag makes the first of its four factory stages unity. */
 if(profile==EQ_FITELITE_PRIMARY_PROFILE && (eq_factory_flags&EQ_FACTORY_ULL_BASS_BYPASS))value_set(&out->param[3],fitelite0409_eq_primary_bypass_config,sizeof(fitelite0409_eq_primary_bypass_config));
 if(!spec->kind)return 1;
 if(spec->kind==2 || spec->kind==3){if(profile!=DMG_EQ_LEGACY_PILOT_PROFILE || bass_bypass)return 0;value_set(&out->param[3],spec->kind==2?dmg_eq_legacy_bass_config:dmg_eq_legacy_cut_config,DMG_EQ_LEGACY_PILOT_SIZE);return 1;}
 struct dmg_eq_biquad stages[DMG_EQ_V2_BAND_COUNT+6];memset(stages,0,sizeof(stages));u32 n=0;
 struct dmg_eq_biquad factory_stage={0};
 int stereo_factory=profile==EQ_DMG_PROFILE_BASE+3;
 if(smini_primary){
  /* Keep every factory stage of the selected calibration, in order, ahead of ours.
   * One L+R record of one to four stages; anything else is not this profile. */
  const unsigned char *cfg=out->param[3].data;u32 size=out->param[3].size,st=size>=16?get16(cfg+14):0;
  if(size<16 || get32(cfg)!=1 || get32(cfg+4)!=6 || get32(cfg+8) || get16(cfg+12) || st<1 || st>4 || size!=16+22*st+2*(st&1) || ((st&1) && get16(cfg+size-2)))return 0;
  for(u32 i=0;i<st;i++){for(int j=0;j<5;j++)stages[n].coeff[j]=(int)get32(cfg+16+i*20+j*4);stages[n++].shift=(short)get16(cfg+16+st*20+i*2);}
 }else if(fit_ull){
  /* No factory stage; the live default is two empty channel records (fixture-pinned). */
  if(p->baseline_size[3]!=28 || get32(p->baseline[3])!=2)return 0;
 }else if(p->expected_enabled && !stereo_factory){const unsigned char *cfg=p->baseline[3];if(p->baseline_size[3]!=40 || get32(cfg)!=1 || get16(cfg+14)!=1)return 0;for(int j=0;j<5;j++)factory_stage.coeff[j]=(int)get32(cfg+16+j*4);factory_stage.shift=(short)get16(cfg+36);if(!bass_bypass)stages[n++]=factory_stage;}
 u32 preamp_index=n;
 if(spec->kind==1){
  int sum=0;for(int i=0;i<5;i++)if(spec->gain[i]>0)sum+=spec->gain[i];stages[n].coeff[0]=dmg_eq_headroom_q30[sum];stages[n++].shift=2;
  for(int i=0;i<5;i++)stages[n++]=dmg_eq_coefficients[i][spec->gain[i]+6];
 }else{
  int sum=0;for(u32 i=0;i<DMG_EQ_V2_BAND_COUNT;i++)if(spec->gain[i]>0)sum+=spec->gain[i];
  stages[n].coeff[0]=spec->headroom_mode?dmg_eq_v2_manual_headroom_q30[-spec->preamp_half_db]:dmg_eq_v2_auto_headroom_q30[sum];stages[n++].shift=2;
  for(u32 i=0;i<DMG_EQ_V2_BAND_COUNT;i++)stages[n++]=dmg_eq_v2_coefficients[i][spec->gain[i]+12];
 }
 /* DMG primary's disabled MSIIR holds a latent -6 dB pregain. Preserve the
  * parameter and compensate only inside our preamp stage when enabling it.
  * floor(2^57 / 67243082) fits signed Q30; its exact product with Q27 pregain
  * is <= unity. Flooring again while combining cannot introduce extra gain.
  * The S mini Media stage has the same disabled shape and the same pregain,
  * and so do the ACE's three Media stages and the S2 Pro Media stage. On the
  * Pocket DS both the Media stage and the Primary stage have it. */
 int ace_media=profile>EQ_ACE_ULL2_PROFILE && profile<EQ_S2PRO_PROFILE_BASE;
 if(profile==EQ_DMG_PROFILE_BASE || profile==EQ_SMINI_MEDIA_PROFILE || profile==EQ_FITELITE_MEDIA_PROFILE || ace_media || profile==EQ_S2PRO_MEDIA_PROFILE || profile==EQ_DS_MEDIA_PROFILE || profile==EQ_DS_PRIMARY_PROFILE){
  if(p->baseline_size[2]!=16 || get32(p->baseline[2]+12)!=67243082U)return 0;
  stages[preamp_index].coeff[0]=(int)(((u64)(u32)stages[preamp_index].coeff[0]*2143197244U)>>30);
 }
 struct eq_value *cfg=&out->param[3];memset(cfg,0,sizeof(*cfg));put32(cfg->data,p->expected_enabled && !smini_primary && !fit_ull?2:1);u32 len=4+config_record(cfg->data+4,6,0,stages,n);
 if(stereo_factory){
  /* DMG media has distinct factory channels: no stage on L, one on R.
   * Keep the R stage first, preserve channel enables and active pregain. */
  const unsigned char *factory=p->baseline[3];
  if(p->baseline_size[3]!=52 || get32(factory)!=2 || get32(factory+4)!=2 || get32(factory+8) || get16(factory+12) || get16(factory+14) || get32(factory+16)!=4 || get32(factory+20) || get16(factory+24) || get16(factory+26)!=1 || get16(factory+50))return 0;
  len=4+config_record(cfg->data+4,2,0,stages,n);
  for(u32 i=n;i;i--)stages[i]=stages[i-1];
  for(int j=0;j<5;j++)stages[0].coeff[j]=(int)get32(factory+28+j*4);stages[0].shift=(short)get16(factory+48);
  len+=config_record(cfg->data+len,4,0,stages,n+1);
 }else if(p->expected_enabled && !smini_primary && !fit_ull)len+=config_record(cfg->data+len,0xfffffff8,0xffff0007,&factory_stage,1);cfg->size=len;
 put32(out->param[0].data,1);
 if(!p->expected_enabled || fit_ull){unsigned char enable[16]={0};put32(enable,1);put32(enable+4,6);put32(enable+12,1);value_set(&out->param[1],enable,16);}return 1;
}
static int channels_shape(const unsigned char *b,u32 n,int enable){
 if(n<4)return 0;u32 count=get32(b),seenlo=0,seenhi=0;if(count<1 || count>2 || n!=4+12*count)return 0;
 for(u32 i=0;i<count;i++){const unsigned char *r=b+4+12*i;u32 lo=get32(r),hi=get32(r+4),v=get32(r+8);if((seenlo&lo)||(seenhi&hi)||(!lo&&!hi))return 0;seenlo|=lo;seenhi|=hi;if(!((!hi && !(lo&~6U)) || (count==1 && lo==0xfffffffe && hi==0xffff0007)))return 0;if(enable?v>1:v>0x7fffffffU)return 0;}return (seenlo&6)==6;
}
static int config_shape(const unsigned char *b,u32 n){
 if(n<4)return 0;u32 count=get32(b),off=4,seenlo=0,seenhi=0;if(count<1 || count>2)return 0;
 for(u32 i=0;i<count;i++){if(n-off<12)return 0;const unsigned char *r=b+off;u32 lo=get32(r),hi=get32(r+4),st=get16(r+10);if(get16(r+8)||st>20 || (!lo&&!hi)||(seenlo&lo)||(seenhi&hi))return 0;
  if(!((!hi && !(lo&~6U)) || (lo==0xfffffffe && hi==0xffff0007 && count==1) || (lo==0xfffffff8 && hi==0xffff0007 && count==2)))return 0;seenlo|=lo;seenhi|=hi;u32 stride=12+22*st+2*(st&1);if(stride>n-off || ((st&1)&&get16(r+stride-2)))return 0;off+=stride;
 }return off==n && (seenlo&6)==6;
}
static int parameter_shape(u32 index,const unsigned char *b,u32 n){if(index==0)return n==4 && get32(b)<=1;if(index<3)return channels_shape(b,n,index==1);return config_shape(b,n);}
static int get_state(const struct eq_identity *id,const struct eq_route *r,eq_get_fn get,struct eq_state *out){
 if(!eq_profile_allowed(r->profile) || !get)return 0;memset(out,0,sizeof(*out));
 for(u32 index=0;index<4;index++){
  union eq_packet packet;memset(&packet,0x5a,sizeof(packet));unsigned char *request=packet.data+16;struct eq_apm *h=(struct eq_apm *)request;u32 cap=dmg_eq_get_capacities[index],total=16+((cap+7)&~7U);memset(request,0,total);h->miid=eq_profile(r->profile)->miid;h->pid=dmg_eq_pids[index];h->size=cap;h->error=0xa5a5a5a5;if(!index)memset(request+16,0xa5,cap);
  if(!route_guard(id,r,1))return 0;int rc=get(r->session_id,request,total),canary=1;for(u32 i=0;i<16;i++)if(packet.data[i]!=0x5a)canary=0;for(u32 i=16+total;i<sizeof(packet.data);i++)if(packet.data[i]!=0x5a)canary=0;if(!canary){eq_io_fatal=1;return 0;}
  int valid=rc==0 && route_guard(id,r,1) && h->miid==eq_profile(r->profile)->miid && h->pid==dmg_eq_pids[index] && !h->error && h->size<=cap && parameter_shape(index,request+16,h->size);
  printf("json={\"op\":\"get\",\"session\":%u,\"profile\":\"%s\",\"miid\":%u,\"pid\":%u,\"rc\":%d,\"valid\":%s,\"payload_hex\":\"",r->session_id,eq_profile(r->profile)->name,h->miid,h->pid,rc,valid?"true":"false");if(h->size<=cap)for(u32 i=0;i<h->size;i++)printf("%02x",request[16+i]);printf("\"}\n");fflush(0);if(!valid)return 0;value_set(&out->param[index],request+16,h->size);
 }return route_guard(id,r,1);
}
/* Downward-expander slopes of an MBDRC config, first and second speaker channel
 * records (a centre record, mask 8, is skipped): 1 all zero (neutralised), 0 one
 * is negative (the factory expander), -1 the layout is not one the patchers know. */
/* The FIT Elite (sun_qrd_sku2) has a 5-band Primary expander and 10-band ULL expanders whose
 * second header word is 0; tools/patch_fitelite.py neutralises the first channel record
 * only, so only that one is read there. The other devices keep their layouts. */
static int mbdrc_expander_state(const unsigned char *b,u32 n){
 if(n<20)return -1;u32 bands=get32(b),channels=get32(b+16);int fit=eq_device==EQ_DEVICE_FITELITE0409;
 if(fit){if((bands!=5 && bands!=10) || get32(b+4)>1 || channels<1 || channels>2)return -1;}
 /* The S2 Pro (pineapple_qrd): a 1-band Primary expander and 10-band ULL and Media
  * expanders whose second header word is 0 (tools/patch_mbdrc_expander_s2pro.py). */
 else if(eq_device==EQ_DEVICE_S2PRO1126){if(!((bands==1 && get32(b+4)==1) || (bands==10 && !get32(b+4))) || channels<1 || channels>2)return -1;}
 else if((bands!=1 && bands!=4 && bands!=10) || get32(b+4)!=1 || channels<1 || channels>3)return -1;
 u32 start=20+4*bands,stride=108*bands-4;if(n!=start+stride*channels)return -1;
 int checked=0,negative=0;
 for(u32 c=0;c<(fit?1:channels);c++){const unsigned char *r=b+start+stride*c;if(get32(r)==8 && !get32(r+4))continue;
  for(u32 i=0;i<bands;i++){int slope=(short)get16(r+44+56*i+12);if(slope>0)return -1;if(slope<0)negative=1;checked++;}}
 return !checked?-1:negative?0:1;
}
/* Reads one parameter of a module of the route's graph. Read only: no set function is reached. */
static unsigned char eq_factory_buffer[16+4096+64] __attribute__((aligned(8)));
static int read_module(const struct eq_identity *id,const struct eq_route *r,eq_get_fn get,u32 miid,u32 pid,u32 cap,const unsigned char **out,u32 *size){
 if(!get || !miid || cap>4096)return 0;memset(eq_factory_buffer,0x5a,sizeof(eq_factory_buffer));unsigned char *request=eq_factory_buffer+16;struct eq_apm *h=(struct eq_apm *)request;u32 total=16+((cap+7)&~7U);memset(request,0,total);h->miid=miid;h->pid=pid;h->size=cap;h->error=0xa5a5a5a5;
 if(!route_guard(id,r,1))return 0;int rc=get(r->session_id,request,total);
 for(u32 i=0;i<16;i++)if(eq_factory_buffer[i]!=0x5a){eq_io_fatal=1;return 0;}for(u32 i=16+total;i<sizeof(eq_factory_buffer);i++)if(eq_factory_buffer[i]!=0x5a){eq_io_fatal=1;return 0;}
 if(rc || !route_guard(id,r,1) || h->miid!=miid || h->pid!=pid || h->error || h->size>cap)return 0;*out=request+16;*size=h->size;return 1;
}
#define EQ_FACTORY_MBDRC_CONFIG 0x08001028
#define EQ_FACTORY_GAIN_VALUE 0x08001006
/* One line per route: the expander verdict (1 neutral, 0 factory, -1 not read) and the
 * Media Gain value in Q13 (-1 not read or no Gain module on this path). */
#define EQ_FACTORY_MSIIR_CONFIG 0x08001022
#define EQ_S2PRO_MEDIA_TUNING 0x434f
static void print_factory_modules(const struct eq_identity *id,const struct eq_route *r,eq_get_fn get){
 u32 expander,gain;eq_factory_modules(r->profile,&expander,&gain);if(!expander && !gain)return;
 /* S2 Pro Media: the factory tuning filter the bass flag flattens. 1 all unity, 0 the factory
  * stages, -1 not read or neither. Printed on that path only, as a third field. */
 int tuning=-2;
 if(r->profile==EQ_S2PRO_MEDIA_PROFILE){const unsigned char *t;u32 n;tuning=-1;
  if(read_module(id,r,get,EQ_S2PRO_MEDIA_TUNING,EQ_FACTORY_MSIIR_CONFIG,908,&t,&n) && n==128)tuning=!memcmp(t,eq_factory_s2pro_media_tuning_flat,128)?1:!memcmp(t,eq_factory_s2pro_media_tuning_stock,128)?0:-1;
  if(eq_io_fatal)return;}
 const unsigned char *data;u32 size;int expander_state=-1;long gain_value=-1;
 if(expander && read_module(id,r,get,expander,EQ_FACTORY_MBDRC_CONFIG,4096,&data,&size))expander_state=mbdrc_expander_state(data,size);
 if(eq_io_fatal)return;
 if(gain && read_module(id,r,get,gain,EQ_FACTORY_GAIN_VALUE,4,&data,&size) && size==4)gain_value=get32(data);
 if(eq_io_fatal)return;
 printf("json={\"op\":\"factory\",\"session\":%u,\"path\":\"%s\",\"expander\":%d,\"gain_q13\":%ld",r->session_id,eq_profile(r->profile)->name,expander_state,gain_value);
 if(tuning>-2)printf(",\"tuning\":%d",tuning);printf("}\n");fflush(0);
}
static int make_plan(const struct eq_state *source,const struct eq_state *target,int restore,struct eq_plan *p){
 memset(p,0,sizeof(*p));p->state[0]=*source;if(!value_equal(&source->param[2],&target->param[2]))return 0;u32 order[3]={3,1,0};if(restore && get32(target->param[0].data)==0){order[0]=0;order[1]=3;order[2]=1;}
 for(u32 i=0;i<3;i++){u32 k=order[i];if(!value_equal(&p->state[p->count].param[k],&target->param[k])){p->index[p->count]=k;p->state[p->count+1]=p->state[p->count];p->state[p->count+1].param[k]=target->param[k];p->count++;}}return state_equal(&p->state[p->count],target);
}
static int set_one(const struct eq_identity *id,const struct eq_route *r,eq_set_fn set,u32 index,const struct eq_value *v){
 if(!set || !eq_profile_allowed(r->profile) || (index!=0&&index!=1&&index!=3) || v->size>908 || !parameter_shape(index,v->data,v->size) || !route_guard(id,r,1))return -1001;
 union eq_packet packet;memset(&packet,0x5a,sizeof(packet));unsigned char *request=packet.data+16;struct eq_apm *h=(struct eq_apm *)request;u32 total=16+((v->size+7)&~7U);memset(request,0,total);h->miid=eq_profile(r->profile)->miid;h->pid=dmg_eq_pids[index];h->size=v->size;memcpy(request+16,v->data,v->size);
 printf("json={\"op\":\"set_intent\",\"session\":%u,\"profile\":\"%s\",\"miid\":%u,\"pid\":%u,\"bytes\":%u}\n",r->session_id,eq_profile(r->profile)->name,h->miid,h->pid,v->size);fflush(0);
 if(!route_guard(id,r,1))return -1001;int rc=set(r->session_id,request,total);for(u32 i=0;i<16;i++)if(packet.data[i]!=0x5a)eq_io_fatal=1;for(u32 i=16+total;i<sizeof(packet.data);i++)if(packet.data[i]!=0x5a)eq_io_fatal=1;printf("json={\"op\":\"set_return\",\"rc\":%d,\"canary\":%s}\n",rc,eq_io_fatal?"false":"true");fflush(0);return eq_io_fatal?-1002:rc;
}
#define EQ_JOURNAL_RECORDS 64
/* reserved is now the selected factory flags. Zero retains the released
 * baseline and layout. Flags bind live ownership to the selected calibration
 * so OFF cannot rebuild a previous generation using today's factory bytes. */
struct eq_record {u32 used,pending,blocked,restore_pending,restore_from_step,reserved;struct eq_identity id;struct eq_route route;struct eq_spec source,target;};
struct eq_journal {u32 magic,version,bytes,crc;struct eq_record record[EQ_JOURNAL_RECORDS];};
/* The v1 disk ABI is immutable: source/target had only five integer gains.
 * Import every record, including paused or interrupted transactions, without
 * rewriting the file during inspect. The next authorized journal_save commits
 * v2 atomically before any DSP mutation, using the same recovery discipline. */
struct eq_spec_v1 {u32 kind;int gain[5];};
struct eq_record_v1 {u32 used,pending,blocked,restore_pending,restore_from_step,reserved;struct eq_identity id;struct eq_route route;struct eq_spec_v1 source,target;};
struct eq_journal_v1 {u32 magic,version,bytes,crc;struct eq_record_v1 record[EQ_JOURNAL_RECORDS];};
_Static_assert(sizeof(struct eq_spec_v1)==24 && sizeof(struct eq_record_v1)==1792 && sizeof(struct eq_journal_v1)==114704,"released v1 journal disk ABI");
static struct eq_journal eq_journal;
static union {struct eq_journal v2;struct eq_journal_v1 v1;} eq_journal_input;
static int eq_directory=-1;
static int eq_journal_factory_mismatch;
static u32 crc32(const void *data,size_t n){const unsigned char *p=data;u32 c=~0U;while(n--){c^=*p++;for(int i=0;i<8;i++)c=(c>>1)^(0xedb88320U&-(c&1));}return ~c;}
static int secure_fd(int fd,int directory){struct stat st;if(fstat(fd,&st))return 0;return st.st_uid==0 && !(st.st_mode&022) && (directory?(st.st_mode&0170000)==0040000:((st.st_mode&0170000)==0100000 && (st.st_mode&0777)==0600 && st.st_nlink==1));}
static int import_spec_v1(const struct eq_spec_v1 *old,struct eq_spec *out){
 memset(out,0,sizeof(*out));if(old->kind>3)return 0;out->kind=old->kind;for(int i=0;i<5;i++)out->gain[i]=old->gain[i];return spec_valid(out);
}
static int read_exact(int fd,void *out,size_t bytes){
 size_t used=0;while(used<bytes){ssize_t n=read(fd,(unsigned char *)out+used,bytes-used);if(n<=0)return 0;used+=(size_t)n;}return 1;
}
/* A bench build may keep its journal elsewhere; the app's helper never does. */
#ifndef EQ_JOURNAL_DIRECTORY
#define EQ_JOURNAL_DIRECTORY "/data/adb/dmg_audio_fix/system-eq"
#endif
static int journal_open(int mutate){
 eq_directory=open(EQ_JOURNAL_DIRECTORY,O_RDONLY|O_DIRECTORY|O_NOFOLLOW|O_CLOEXEC);if(eq_directory<0 || !secure_fd(eq_directory,1) || flock(eq_directory,(mutate?LOCK_EX:LOCK_SH)|LOCK_NB))return 0;
 memset(&eq_journal,0,sizeof(eq_journal));int fd=openat(eq_directory,"journal.bin",O_RDONLY|O_NOFOLLOW|O_CLOEXEC);if(fd<0)return eq_errno==2;
 if(!secure_fd(fd,0)){close(fd);return 0;}
 memset(&eq_journal_input,0,sizeof(eq_journal_input));unsigned char *raw=(unsigned char *)&eq_journal_input;
 if(!read_exact(fd,raw,16)){close(fd);return 0;}u32 version=get32(raw+4),bytes=get32(raw+8),sum=get32(raw+12);
 size_t expected=version==1?sizeof(struct eq_journal_v1):version==2?sizeof(struct eq_journal):0;
 if(get32(raw)!=0x45514a32 || !expected || bytes!=expected || !read_exact(fd,raw+16,expected-16)){close(fd);return 0;}
 unsigned char extra;int more=(int)read(fd,&extra,1);close(fd);put32(raw+12,0);if(more!=0 || sum!=crc32(raw,expected))return 0;put32(raw+12,sum);
 if(version==2)eq_journal=eq_journal_input.v2;
 else{
  for(u32 i=0;i<EQ_JOURNAL_RECORDS;i++){
   const struct eq_record_v1 *old=&eq_journal_input.v1.record[i];struct eq_record *r=&eq_journal.record[i];
   r->used=old->used;r->pending=old->pending;r->blocked=old->blocked;r->restore_pending=old->restore_pending;r->restore_from_step=old->restore_from_step;r->reserved=old->reserved;r->id=old->id;r->route=old->route;
   if(old->used && (!import_spec_v1(&old->source,&r->source) || !import_spec_v1(&old->target,&r->target)))return 0;
  }
  eq_journal.magic=0x45514a32;eq_journal.version=2;eq_journal.bytes=sizeof(eq_journal);eq_journal.crc=crc32(&eq_journal,sizeof(eq_journal));
 }
 for(u32 i=0;i<EQ_JOURNAL_RECORDS;i++){const struct eq_record *r=&eq_journal.record[i];if(r->used>1 || r->pending>1 || r->blocked>1 || r->restore_pending>1 || r->restore_from_step>3 || (r->restore_pending&&!r->pending) || !eq_factory_flags_valid(r->reserved) || (version==1 && r->reserved))return 0;if(r->used && (!eq_profile_allowed(r->route.profile) || !spec_valid(&r->source) || !spec_valid(&r->target) || !memchr(r->id.boot,0,sizeof(r->id.boot))))return 0;for(u32 j=0;j<i;j++)if(r->used && eq_journal.record[j].used && same_incarnation(&r->id,&r->route,&eq_journal.record[j].id,&eq_journal.record[j].route))return 0;}return 1;
}
static int journal_save(void){
#ifdef DMG_EQ_TEST_TRANSPORT
 extern int eq_test_journal_save(void);
 return eq_test_journal_save();
#else
 eq_journal.magic=0x45514a32;eq_journal.version=2;eq_journal.bytes=sizeof(eq_journal);eq_journal.crc=0;eq_journal.crc=crc32(&eq_journal,sizeof(eq_journal));
 unlinkat(eq_directory,"journal.tmp",0);int fd=openat(eq_directory,"journal.tmp",O_WRONLY|O_CREAT|O_EXCL|O_NOFOLLOW|O_CLOEXEC,0600);if(fd<0)return 0;int ok=secure_fd(fd,0) && fchmod(fd,0600)==0 && write(fd,&eq_journal,sizeof(eq_journal))==(ssize_t)sizeof(eq_journal) && fsync(fd)==0;close(fd);if(!ok)return 0;return renameat(eq_directory,"journal.tmp",eq_directory,"journal.bin")==0 && fsync(eq_directory)==0;
#endif
}
static struct eq_record *find_record(const struct eq_identity *id,const struct eq_route *route){struct eq_record *found=0;for(u32 i=0;i<EQ_JOURNAL_RECORDS;i++)if(eq_journal.record[i].used && same_incarnation(id,route,&eq_journal.record[i].id,&eq_journal.record[i].route)){if(found)return 0;found=&eq_journal.record[i];}return found;}
static struct eq_record *new_record(const struct eq_identity *id,const struct eq_route *route){if(!eq_profile_allowed(route->profile) || !eq_factory_flags_valid(eq_factory_flags))return 0;for(u32 i=0;i<EQ_JOURNAL_RECORDS;i++){struct eq_record *r=&eq_journal.record[i];if(!r->used || r->id.pid!=id->pid || r->id.ticks!=id->ticks || strcmp(r->id.boot,id->boot)){memset(r,0,sizeof(*r));r->used=1;r->reserved=eq_factory_flags;r->id=*id;r->route=*route;return r;}}return 0;}
static int known_state(const struct eq_route *route,const struct eq_state *actual,struct eq_record *record,struct eq_spec *source,struct eq_plan *pending,u32 *position){
 struct eq_state expected;memset(source,0,sizeof(*source));*position=0;memset(pending,0,sizeof(*pending));
 if(record && record->reserved!=eq_factory_flags)return 0;
 if(build_state(route->profile,source,&expected) && state_equal(actual,&expected))return 1;
 for(u32 kind=2;kind<=3;kind++){source->kind=kind;if(build_state(route->profile,source,&expected) && state_equal(actual,&expected))return 1;}memset(source,0,sizeof(*source));
 if(!record)return 0;
 if(!record->pending){*source=record->target;return build_state(route->profile,source,&expected) && state_equal(actual,&expected);}
 struct eq_state from,to;if(!build_state(route->profile,&record->source,&from) || !build_state(route->profile,&record->target,&to) || !make_plan(&from,&to,record->target.kind==0,pending))return 0;
 if(record->restore_pending){if(record->restore_from_step>pending->count)return 0;from=pending->state[record->restore_from_step];struct eq_spec base={0};if(!build_state(route->profile,&base,&to) || !make_plan(&from,&to,1,pending))return 0;}
 else {if(state_equal(actual,&from)){*source=record->source;return 1;}if(state_equal(actual,&to)){*source=record->target;return 1;}}
 for(u32 i=0;i<=pending->count;i++)if(state_equal(actual,&pending->state[i])){*source=record->source;*position=i;return 2;}return 0;
}
/* A stopped/prepared graph can resume with its coefficients intact. Only a
 * complete stable roster can retire ownership; absence from active RX is not
 * closure. A new graph for the same session cannot keep the previous graph. */
static int record_alive(const struct eq_record *record,const struct eq_snapshot *snapshot){
 if(record->id.pid!=snapshot->id.pid || record->id.ticks!=snapshot->id.ticks || strcmp(record->id.boot,snapshot->id.boot))return 0;
 for(u32 i=0;i<snapshot->presence_count;i++){const struct eq_presence *p=&snapshot->presence[i];if(p->session_id==record->route.session_id && p->session==record->route.session){if(p->state==0 && p->graph==0)return 0;return p->graph==record->route.graph;}}
 return 0;
}
static int journal_lifecycle(const struct eq_snapshot *snapshot,int mutate,u32 *remaining){
 eq_journal_factory_mismatch=0;*remaining=0;
 for(u32 i=0;i<EQ_JOURNAL_RECORDS;i++){const struct eq_record *r=&eq_journal.record[i];if(r->used && record_alive(r,snapshot) && r->reserved!=eq_factory_flags){eq_journal_factory_mismatch=1;return 0;}}
 int changed=0;*remaining=0;for(u32 i=0;i<EQ_JOURNAL_RECORDS;i++){struct eq_record *r=&eq_journal.record[i];if(!r->used)continue;if(record_alive(r,snapshot))(*remaining)++;else{memset(r,0,sizeof(*r));changed=1;}}
 return !changed || !mutate || journal_save();
}
/* A record whose stream was reconnected follows it, so that the stream keeps
 * one record: left behind, the old one would stay alive with the session and
 * count as a restore that nothing can complete. Only a record without its own
 * route moves, only to the one route that is its stream, and never onto a
 * route another record holds. The move is written with the next journal save. */
static void journal_follow_reconnects(const struct eq_snapshot *snapshot){
 for(u32 i=0;i<EQ_JOURNAL_RECORDS;i++){
  struct eq_record *r=&eq_journal.record[i];if(!r->used)continue;u32 own=0,moved=0,at=0;
  for(u32 j=0;j<snapshot->count;j++){
   if(same_incarnation(&r->id,&r->route,&snapshot->id,&snapshot->routes[j]))own++;
   else if(same_stream_reconnected(&r->id,&r->route,&snapshot->id,&snapshot->routes[j])){moved++;at=j;}
  }
  if(own || moved!=1)continue;int held=0;
  for(u32 k=0;k<EQ_JOURNAL_RECORDS;k++)if(k!=i && eq_journal.record[k].used && same_incarnation(&eq_journal.record[k].id,&eq_journal.record[k].route,&snapshot->id,&snapshot->routes[at]))held=1;
  if(!held)r->route=snapshot->routes[at];
 }
}
static int alias_state(const struct eq_snapshot *snapshot,const struct eq_route *route,const struct eq_state *actual,struct eq_spec *source){
 for(u32 i=0;i<EQ_JOURNAL_RECORDS;i++){const struct eq_record *r=&eq_journal.record[i];if(!r->used || r->pending || r->blocked || r->reserved!=eq_factory_flags || r->route.profile!=route->profile || (r->target.kind!=1 && r->target.kind!=4))continue;
  for(u32 j=0;j<snapshot->count;j++)if(same_incarnation(&r->id,&r->route,&snapshot->id,&snapshot->routes[j])){struct eq_state expected;if(build_state(route->profile,&r->target,&expected) && state_equal(actual,&expected) && route_guard(&snapshot->id,&snapshot->routes[j],1)){*source=r->target;return 1;}}
 }return 0;
}
#endif
