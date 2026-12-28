/* Root-only headphone EQ over USB for the Pocket DMG 0708, and for nothing else.
 * It writes ten bands to the one filter stage that the app's own calibration file adds to the USB
 * device path (tools/patch_usb_stage.py, instance 0x4935), through a USB playback session that is
 * running. The stage is not in any factory file, so there is no factory state to keep: off is the
 * module switched off, and the DSP forgets everything when the last USB stream closes. Nothing is
 * stored. The speakers and their stages are never named here.
 *   usb-eq-native status
 *   usb-eq-native off
 *   usb-eq-native set <ten gains in half dB, -12..12>     (all zero is off)
 */
#include "eq_discovery.h"
#include "usb_eq_engine.h"
static int route_profile(const struct eq_keys *keys){(void)keys;return -1;}
struct usb_apm {u32 miid,pid,size,error;};
typedef int (*usb_get_fn)(u32,void *,size_t);
typedef int (*usb_set_fn)(u32,void *,size_t);
struct usb_route {u32 session,stream,media[4],device_media[4];};
struct usb_routes {struct eq_identity id;u32 count,foreign;struct usb_route route[8];};
static const char *usb_error="none";
static int usb_fatal;
static int usb_guard(void){
 if(getuid()!=0 || !property_is("ro.build.display.id","01.00_20250708_private_user") || !property_is("ro.product.model","Pocket DMG") || !property_is("ro.product.device.type","AR02") || !select_eq_device(EQ_DEVICE_DMG0708))return 0;
 static const char *commands[]={"/system/bin/sha256sum /vendor/lib64/libagmclient.so","/system/bin/sha256sum /vendor/lib64/libagm.so","/system/bin/sha256sum /vendor/lib64/libar-gsl.so","/system/bin/sha256sum /vendor/lib64/vendor.qti.hardware.AGMIPC@1.0-impl.so"};
 static const char *hashes[]={"211cf2758d648ad2477c3bddc805f89a7e31db9c4c691a60d2cac0bb3bb8d1cb","e66438ef0743582700cf82a6d9feea9b69f715655c672a5b54f069ea89080374","04ff78634b6c8b20a1284265638d046a03935fb7e63fa882370634f7ce686611","00fd59b33a3027e6be2752df3cab4acea3d3df112e5e0dfed4e618cacdf88cba"};char actual[65];
 for(int i=0;i<4;i++)if(!file_hash(commands[i],actual) || strcmp(actual,hashes[i]))return 0;
 /* The loaded calibration must be one of the app's files that carry the stage. */
 if(!file_hash("/system/bin/sha256sum /vendor/etc/acdbdata/kalama_qrd_dvt/QRD_DVT_acdb_cal.acdb",actual))return 0;
 for(u32 i=0;i<EQ_FACTORY_DSP_HASH_COUNT;i++){const struct eq_factory_dsp_hash *entry=&eq_factory_dsp_hashes[i];if(!strcmp(entry->profile,"0708") && !strcmp(entry->sha256,actual))return (entry->mask&EQ_FACTORY_USB_STAGE) && entry->mask<128;}
 return 0;
}
/* The playing output sessions whose one active backend is the USB device (device key
 * 0xa2000000 = 0xa2000005, as read on every USB path 2026-12-25). Read twice the same or refused. */
static int usb_discover(struct usb_routes *out){
 struct eq_reader *m=&eq_memory;memset(m,0,sizeof(*m));m->fd=-1;memset(out,0,sizeof(*out));
 if(!identity_read(&out->id) || !maps_read(m,&out->id))return 0;char path[80];snprintf(path,sizeof(path),"/proc/%u/mem",out->id.pid);m->fd=open(path,O_RDONLY|O_CLOEXEC);if(m->fd<0)return 0;
 unsigned char raw[288],head[16];u64 seen[64]={0};u32 count=0;int ok=0;
 if(!memory_read(m,out->id.bias+eq_session_pool_offset(),raw,8,1))goto done;out->id.pool=pointer64(raw);if(!out->id.pool || out->id.pool%8 || !memory_read(m,out->id.pool,head,16,1))goto done;
 u64 at=pointer64(head),tail=pointer64(head+8),previous=out->id.pool;
 while(at!=out->id.pool){
  if(!at || at%8 || count>=63)goto done;for(u32 i=0;i<count;i++)if(seen[i]==at)goto done;seen[count++]=at;
  unsigned char session[200];if(!memory_read(m,at,session,sizeof(session),1) || pointer64(session+8)!=previous)goto done;
  u32 state=get32(session+0x14),direction=get32(session+0x70);if(state>4 || direction>3)goto done;
  if(state==3 && direction==1){
   struct usb_route r;memset(&r,0,sizeof(r));r.session=get32(session+0x10);for(int i=0;i<4;i++)r.media[i]=get32(session+0xb8+i*4);
   struct eq_keys sg;if(!keys_read(m,session,0x18,&sg))goto done;r.stream=stream_key(&sg);
   u64 ah=at+0x48,aa=pointer64(session+0x48),ap=ah,atail=pointer64(session+0x50),aseen[8];u32 an=0,active=0,usb=0;
   while(aa!=ah){
    if(!aa || aa%8 || an>=8)goto done;for(u32 i=0;i<an;i++)if(aseen[i]==aa)goto done;aseen[an++]=aa;unsigned char aif[104];if(!memory_read(m,aa,aif,sizeof(aif),1) || pointer64(aif+8)!=ap)goto done;u32 ast=get32(aif+0x20);if(ast>6)goto done;
    if(ast==6){active++;u64 device=pointer64(aif+0x18);unsigned char dm[64];struct eq_keys dg;if(!device || !memory_read(m,device+0xa8,dm,64,1) || !keys_read(m,dm,0x10,&dg))goto done;
     if(dg.n==1 && key_equals(&dg,0xa2000000,0xa2000005)){usb++;for(int i=0;i<4;i++)r.device_media[i]=get32(dm+i*4);}
    }ap=aa;aa=pointer64(aif);
   }if(ap!=atail)goto done;
   if(usb){if(usb!=1 || active!=1)out->foreign++;else if(out->count<8)out->route[out->count++]=r;else out->foreign++;}
  }previous=at;at=pointer64(session);
 }if(previous!=tail)goto done;
 for(u32 i=0;i<m->saved_n;i++)if(!memory_read(m,m->saved[i].address,raw,m->saved[i].length,0))goto done;
 struct eq_identity end;if(!identity_read(&end) || end.pid!=out->id.pid || end.ticks!=out->id.ticks || strcmp(end.boot,out->id.boot) || !maps_read(m,&end) || end.bias!=out->id.bias)goto done;ok=1;
done:close(m->fd);m->fd=-1;return ok;
}
/* The route is still the one that was read: asked again before and after every call. */
static int usb_still(const struct usb_routes *first){
 struct usb_routes now;if(!usb_discover(&now) || memcmp(&now.id,&first->id,sizeof(now.id)) || now.count!=first->count || now.foreign!=first->foreign)return 0;
 return !memcmp(now.route,first->route,sizeof(now.route));
}
static unsigned char usb_packet[16+16+USB_EQ_CONFIG_MAX+8+16];
/* Reads one parameter of the stage: the answer's size, or -1. */
static int usb_get(const struct usb_routes *routes,usb_get_fn get,u32 pid,unsigned char *out,u32 cap){
 if(cap>USB_EQ_CONFIG_MAX+8 || !usb_still(routes))return -1;memset(usb_packet,0x5a,sizeof(usb_packet));unsigned char *request=usb_packet+16;struct usb_apm *h=(struct usb_apm *)request;u32 total=16+((cap+7)&~7U);
 memset(request,0,total);h->miid=USB_EQ_INSTANCE;h->pid=pid;h->size=cap;h->error=0xa5a5a5a5;int rc=get(routes->route[0].session,request,total);
 for(u32 i=0;i<16;i++)if(usb_packet[i]!=0x5a)usb_fatal=1;for(u32 i=16+total;i<sizeof(usb_packet);i++)if(usb_packet[i]!=0x5a)usb_fatal=1;
 if(usb_fatal || rc || h->miid!=USB_EQ_INSTANCE || h->pid!=pid || h->error || h->size>cap || !usb_still(routes))return -1;
 memcpy(out,request+16,h->size);return (int)h->size;
}
static int usb_set(const struct usb_routes *routes,usb_set_fn set,u32 pid,const unsigned char *data,u32 size){
 if(size>USB_EQ_CONFIG_MAX || !usb_still(routes))return 0;memset(usb_packet,0x5a,sizeof(usb_packet));unsigned char *request=usb_packet+16;struct usb_apm *h=(struct usb_apm *)request;u32 total=16+((size+7)&~7U);
 memset(request,0,total);h->miid=USB_EQ_INSTANCE;h->pid=pid;h->size=size;memcpy(request+16,data,size);int rc=set(routes->route[0].session,request,total);
 for(u32 i=0;i<16;i++)if(usb_packet[i]!=0x5a)usb_fatal=1;for(u32 i=16+total;i<sizeof(usb_packet);i++)if(usb_packet[i]!=0x5a)usb_fatal=1;
 return !usb_fatal && !rc;
}
static int usb_integer(const char *text,int *out){
 int sign=1,n=0,value=0;if(*text=='-'){sign=-1;text++;}if(!*text || (*text=='0' && (text[1] || sign<0)))return 0;
 for(;*text;text++,n++){if(n>=2 || *text<'0' || *text>'9')return 0;value=value*10+*text-'0';}if(value>12)return 0;*out=sign*value;return 1;
}
/* The manual level in half decibels, -48..0, in its one spelling. */
static int usb_level(const char *text,int *out){
 int sign=1,n=0,value=0;if(*text=='-'){sign=-1;text++;}if(!*text || (*text=='0' && (text[1] || sign<0)))return 0;
 for(;*text;text++,n++){if(n>=2 || *text<'0' || *text>'9')return 0;value=value*10+*text-'0';}if(value>48 || (value && sign>0))return 0;*out=sign*value;return 1;
}
static int usb_finish(const char *status,int success){printf("usb_eq_status=%s\nerror=%s\nsuccess=%d\n",status,usb_error,success);fflush(0);return success?0:1;}
static int usb_main(int argc,char **argv,char **envp){
 (void)envp;alarm(25);int gain[DMG_EQ_V2_BAND_COUNT]={0},mode=-1,manual=0,preamp=0;
 if(argc==2 && !strcmp(argv[1],"status"))mode=0;else if(argc==2 && !strcmp(argv[1],"off"))mode=1;
 /* set <auto|manual> <level in half dB, -48..0> <ten gains>: a setting that changes nothing is "off". */
 else if(argc==14 && !strcmp(argv[1],"set")){
  mode=2;if(!strcmp(argv[2],"manual"))manual=1;else if(strcmp(argv[2],"auto"))mode=-1;
  if(!usb_level(argv[3],&preamp))mode=-1;for(int i=0;i<10;i++)if(!usb_integer(argv[4+i],&gain[i]))mode=-1;
  if(mode==2 && usb_eq_nothing(gain,manual,preamp))mode=1;
 }
 printf("usb_eq=1\n");
 if(mode<0){usb_error="usage";return usb_finish("refused",0);}
 if(!usb_guard()){printf("usb_eq_supported=0\n");usb_error="unsupported_device_libraries_or_calibration";usb_finish("unsupported",0);return 3;}
 printf("usb_eq_supported=1\n");
 struct usb_routes routes;if(!usb_discover(&routes)){usb_error="route_not_stable";usb_finish("waiting_for_stable_route",0);return 5;}
 printf("usb_route_count=%u\nusb_other_count=%u\n",routes.count,routes.foreign);
 for(u32 i=0;i<routes.count;i++){const struct usb_route *r=&routes.route[i];printf("usb_route_%u_session=%u\nusb_route_%u_stream=%s\nusb_route_%u_source_rate=%u\nusb_route_%u_device_rate=%u\nusb_route_%u_device_channels=%u\nusb_route_%u_device_format=%u\n",i,r->session,i,stream_name(r->stream),i,r->media[0],i,r->device_media[0],i,r->device_media[1],i,r->device_media[2]);}
 if(routes.foreign){usb_error="unrecognised_usb_route";return usb_finish("unsupported_route",0);}
 if(!routes.count)return usb_finish("idle",1);
 /* One USB end serves every stream on it: all of them must name the same shape. */
 const u32 *dm=routes.route[0].device_media;for(u32 i=1;i<routes.count;i++)if(memcmp(dm,routes.route[i].device_media,sizeof(routes.route[i].device_media))){usb_error="usb_end_differs";return usb_finish("unsupported_route",0);}
 printf("usb_rate=%u\nusb_format=%u\n",dm[0],dm[2]);
 /* At 32 bit the DSP passes the stage over (heard 2026-12-25); 16 and 24 bit are the working ends. */
 if(dm[2]==5){usb_error="usb_end_is_32_bit";return usb_finish("unsupported_bit_width",0);}
 if(dm[1]!=2 || dm[2]<2 || dm[2]>4 || dm[3]!=1){usb_error="usb_end_shape";return usb_finish("unsupported_route",0);}
 int rate=usb_eq_rate_index(dm[0]);
 void *library=dlopen("/vendor/lib64/libagmclient.so",2);usb_get_fn get=library?(usb_get_fn)dlsym(library,"agm_session_get_params"):0;usb_set_fn set=library?(usb_set_fn)dlsym(library,"agm_session_set_params"):0;
 unsigned char answer[USB_EQ_CONFIG_MAX+8],wanted[USB_EQ_CONFIG_MAX];
 if(rate<0){
  /* A rate without a table (above 384 kHz): no curve can be made for it. A write (never the
     status read) leaves the stage switched off, so that no curve made for another rate stays in it. */
  usb_error="usb_rate_without_table";
  if(mode!=0 && get && set && usb_get(&routes,get,USB_EQ_PARAM_ENABLE,answer,4)==4 && get32(answer)==1 && !usb_fatal){
   unsigned char off[16];put32(off,1);put32(off+4,USB_EQ_MASK_LO);put32(off+8,USB_EQ_MASK_HI);put32(off+12,0);unsigned char zero[4]={0};
   int ok=usb_set(&routes,set,USB_EQ_PARAM_CHANNELS,off,16);ok=usb_set(&routes,set,USB_EQ_PARAM_ENABLE,zero,4) && ok;
   printf("usb_eq_changed=1\nusb_eq_switched_off=%d\n",ok && usb_get(&routes,get,USB_EQ_PARAM_ENABLE,answer,4)==4 && get32(answer)==0);
  }
  return usb_finish("unsupported_rate",0);
 }
 if(!get || !set){usb_error="agm_client";return usb_finish("failed",0);}
 int size=usb_get(&routes,get,USB_EQ_PARAM_ENABLE,answer,4);
 if(usb_fatal){usb_error="memory_guard";return usb_finish("failed",0);}
 if(size!=4 || get32(answer)>1){usb_error="stage_not_in_this_route";return usb_finish("stage_missing",0);}
 u32 module_on=get32(answer);size=usb_get(&routes,get,USB_EQ_PARAM_CHANNELS,answer,100);
 int channels_on=size>0 && usb_eq_channels_are(answer,(u32)size,1);
 printf("usb_eq_module=%u\nusb_eq_channels=%d\n",module_on,channels_on);
 if(mode==0)return usb_finish(module_on && channels_on?"on":"off",1);
 if(mode==1){
  /* Off: the channels' switch as a fresh path has it, then the module's own. */
  if(!module_on && !channels_on){printf("usb_eq_changed=0\n");return usb_finish("off",1);}
  unsigned char off[16];put32(off,1);put32(off+4,USB_EQ_MASK_LO);put32(off+8,USB_EQ_MASK_HI);put32(off+12,0);unsigned char zero[4]={0};
  int ok=usb_set(&routes,set,USB_EQ_PARAM_CHANNELS,off,16);ok=usb_set(&routes,set,USB_EQ_PARAM_ENABLE,zero,4) && ok;
  size=usb_get(&routes,get,USB_EQ_PARAM_ENABLE,answer,4);printf("usb_eq_changed=1\n");
  if(!ok || size!=4 || get32(answer)){usb_error=usb_fatal?"memory_guard":"switch_off_not_confirmed";return usb_finish("failed",0);}
  return usb_finish("off",1);
 }
 u32 wanted_size=usb_eq_config(rate,gain,manual,preamp,wanted);if(!wanted_size){usb_error="curve";return usb_finish("refused",0);}
 size=usb_get(&routes,get,USB_EQ_PARAM_CONFIG,answer,USB_EQ_CONFIG_MAX+8);
 if(module_on && channels_on && size>0 && usb_eq_config_same(answer,(u32)size,wanted,wanted_size)){printf("usb_eq_changed=0\n");return usb_finish("on",1);}
 unsigned char on[16];put32(on,1);put32(on+4,USB_EQ_MASK_LO);put32(on+8,USB_EQ_MASK_HI);put32(on+12,1);unsigned char one[4]={1,0,0,0};
 int ok=usb_set(&routes,set,USB_EQ_PARAM_CONFIG,wanted,wanted_size) && usb_set(&routes,set,USB_EQ_PARAM_CHANNELS,on,16) && usb_set(&routes,set,USB_EQ_PARAM_ENABLE,one,4);
 printf("usb_eq_changed=1\n");
 if(!ok){
  /* Half written: leave the stage switched off instead of half set. */
  unsigned char zero[4]={0};if(!usb_fatal)usb_set(&routes,set,USB_EQ_PARAM_ENABLE,zero,4);
  usb_error=usb_fatal?"memory_guard":"write_refused";return usb_finish("failed",0);
 }
 size=usb_get(&routes,get,USB_EQ_PARAM_ENABLE,answer,4);int confirmed=size==4 && get32(answer)==1;
 size=usb_get(&routes,get,USB_EQ_PARAM_CHANNELS,answer,100);confirmed=confirmed && size>0 && usb_eq_channels_are(answer,(u32)size,1);
 if(!confirmed){usb_error=usb_fatal?"memory_guard":"switch_on_not_confirmed";return usb_finish("failed",0);}
 size=usb_get(&routes,get,USB_EQ_PARAM_CONFIG,answer,USB_EQ_CONFIG_MAX+8);
 printf("usb_eq_config_read_back=%d\n",size>0 && usb_eq_config_same(answer,(u32)size,wanted,wanted_size));
 return usb_finish("on",1);
}
__attribute__((used)) static void usb_start(void *raw){static const void *structors[4]={0,0,0,0};__libc_init(raw,0,usb_main,structors);}
__asm__(".text; .global _start; .type _start,%function; _start: bti j; mov x29,#0; mov x30,#0; mov x0,sp; b usb_start; .size _start, .-_start");
