/* Experimental root-only speaker EQ for EVO 0708, DMG 0708/0303, S mini 0123, FIT Elite 0409, ACE 0728 and S2 Pro 1126. No route ownership or playback API.
 * Only recognized active stereo speaker graphs on the 48 kHz speaker device
 * (48 or 44.1 kHz PCM or music-codec streams, plus hi-res and mono on direct
 * PCM and compressed offload; see eq_discovery.h), exact
 * library/profile hashes, and exact factory or locally journaled generated
 * states authorize mutations. Filters are designed for the 48 kHz device rate.
 * Every GET/SET compares current metadata before/after; this API has no atomic CAS.
 */
#include "eq_engine.h"
static const char *eq_error="none";
static u32 active_count,changed_count,unknown_count,modified_count,pilot_active,failed_count,paths_mask,restore_pending_count;
static int support_guard(void){
 int fw0708=property_is("ro.build.display.id","01.00_20250708_private_user"),fw0303=property_is("ro.build.display.id","01.00_20260303_private_user"),fwsmini=property_is("ro.build.display.id","01.00_20260123_private_user"),fwfit=property_is("ro.build.display.id","01.00_20260409_private_user"),fwace=property_is("ro.build.display.id","01.00_20250728_private_user"),fws2pro=property_is("ro.build.display.id","01.00_20251126_private_user");
 if(getuid()!=0 || (!fw0708 && !fw0303 && !fwsmini && !fwfit && !fwace && !fws2pro))return 0;
 /* Pocket FIT Elite 0409: its own platform, libraries and calibration path; nothing below is shared with the kalama devices. */
 if(fwfit){
  if(!property_is("ro.product.model","Pocket FIT Elite") || !property_is("ro.product.device.type","") || !select_eq_device(EQ_DEVICE_FITELITE0409))return 0;
  static const char *fit_commands[]={"/system/bin/sha256sum /vendor/lib64/libagmclient.so","/system/bin/sha256sum /vendor/lib64/libagm.so","/system/bin/sha256sum /vendor/lib64/libar-gsl.so","/system/bin/sha256sum /vendor/lib64/libagmipcservice.so","/system/bin/sha256sum /vendor/lib64/vendor.qti.hardware.agm-V1-ndk.so"};
  static const char *fit_hashes[]={"a1b7e7e9045be9c3d9999c150997f3e695d221921b830f24ae7d003b830c0d37","33606803f91c30485919b2684cd593c60d2bbbb919480702db1f9be08fa7befa","4da4f07af25431624ab7a7fedf34a7158a969ce2714de6d5e38e958b742f9050","c9a82064597778882ae4af970be97e3d792cbdc16693234fd2326965bd749051","4ba5c9d0216f89de7e68f8b9e1625037b5ea172c96deda2ab36aae864350ff46"};char fit_actual[65];
  for(int i=0;i<5;i++)if(!file_hash(fit_commands[i],fit_actual) || strcmp(fit_actual,fit_hashes[i]))return 0;
  if(!file_hash("/system/bin/sha256sum /vendor/etc/acdbdata/sun_qrd_sku2/QRD_sun_sku2_acdb_cal.acdb",fit_actual))return 0;return select_eq_factory_hash(fit_actual);
 }
 /* Pocket S2 Pro 1126: its own platform, libraries and calibration path; nothing below is shared with the kalama devices. */
 if(fws2pro){
  if(!property_is("ro.product.model","Pocket S2 Pro") || !property_is("ro.product.device.type","") || !select_eq_device(EQ_DEVICE_S2PRO1126))return 0;
  static const char *s2pro_commands[]={"/system/bin/sha256sum /vendor/lib64/libagmclient.so","/system/bin/sha256sum /vendor/lib64/libagm.so","/system/bin/sha256sum /vendor/lib64/libar-gsl.so","/system/bin/sha256sum /vendor/lib64/vendor.qti.hardware.AGMIPC@1.0-impl.so"};
  static const char *s2pro_hashes[]={"b64bcb27fc26d8c5f4688ce00ae0850fde59019f697882013527b7155071d9d6","6dcbe98d127d22dc1b94d74656ecb6adea10e81f4667eb6640b29b08989beefd","ac1c76711622b9388b72e50d19731e3f4edbddfec8b10eca160772121af8aee1","e40e31fc1f2432dbf9be42472b8fbad49af84ed2d7c4520baa48f820c0b1b391"};char s2pro_actual[65];
  for(int i=0;i<4;i++)if(!file_hash(s2pro_commands[i],s2pro_actual) || strcmp(s2pro_actual,s2pro_hashes[i]))return 0;
  if(!file_hash("/system/bin/sha256sum /vendor/etc/acdbdata/pineapple_qrd/QRD_acdb_cal.acdb",s2pro_actual))return 0;return select_eq_factory_hash(s2pro_actual);
 }
 /* The libraries below are the same files on DMG 0303, S mini 0123 and ACE 0728 as on 0708; EVO has 0708 only. */
 u32 candidate=property_is("ro.product.model","Pocket EVO") && property_is("ro.product.device.type","AR07")?(fw0708?EQ_DEVICE_EVO0708:EQ_DEVICE_UNSELECTED):property_is("ro.product.model","Pocket DMG") && property_is("ro.product.device.type","AR02")?(fw0708?EQ_DEVICE_DMG0708:fw0303?EQ_DEVICE_DMG0303:EQ_DEVICE_UNSELECTED):property_is("ro.product.model","Pocket S mini") && property_is("ro.product.device.type","AR16") && fwsmini?EQ_DEVICE_SMINI0123:property_is("ro.product.model","Pocket ACE") && property_is("ro.product.device.type","AR06") && fwace?EQ_DEVICE_ACE0728:EQ_DEVICE_UNSELECTED;
 if(!select_eq_device(candidate))return 0;
 static const char *commands[]={"/system/bin/sha256sum /vendor/lib64/libagmclient.so","/system/bin/sha256sum /vendor/lib64/libagm.so","/system/bin/sha256sum /vendor/lib64/libar-gsl.so","/system/bin/sha256sum /vendor/lib64/vendor.qti.hardware.AGMIPC@1.0-impl.so"};
 static const char *hashes[]={"211cf2758d648ad2477c3bddc805f89a7e31db9c4c691a60d2cac0bb3bb8d1cb","e66438ef0743582700cf82a6d9feea9b69f715655c672a5b54f069ea89080374","04ff78634b6c8b20a1284265638d046a03935fb7e63fa882370634f7ce686611","00fd59b33a3027e6be2752df3cab4acea3d3df112e5e0dfed4e618cacdf88cba"};char actual[65];
 for(int i=0;i<4;i++)if(!file_hash(commands[i],actual) || strcmp(actual,hashes[i]))return 0;
 if(!file_hash("/system/bin/sha256sum /vendor/etc/acdbdata/kalama_qrd_dvt/QRD_DVT_acdb_cal.acdb",actual))return 0;return select_eq_factory_hash(actual);
}
static int spec_equal(const struct eq_spec *a,const struct eq_spec *b){return !memcmp(a,b,sizeof(*a));}
/* Metadata-only monitoring deliberately has no journal/DSP API dependency.
 * A supported route means it passed the current format/topology gates, never
 * that EQ is enabled or its coefficients have been read back. */
static void print_monitor_route(u32 index,u32 session,const char *path,u32 stream,u32 reasons,const u32 *source,const u32 *device){
 printf("route_%u_session=%u\nroute_%u_path=%s\nroute_%u_stream=%s\nroute_%u_supported=%u\nroute_%u_reason_flags=%u\n",index,session,index,path,index,stream_name(stream),index,reasons?0:1,index,reasons);
 static const char *names[]={"rate","channels","format","data_format"};
 for(u32 i=0;i<4;i++)printf("route_%u_source_%s=%u\nroute_%u_device_%s=%u\n",index,names[i],source[i],index,names[i],device[i]);
}
static int monitor_routes(void){
 printf("eq_monitor=1\n");fflush(0);alarm(8);
 if(!support_guard()){printf("eq_supported=0\neq_status=unsupported\nerror=unsupported_profile_or_libraries\nsuccess=0\n");return 3;}
 printf("eq_supported=1\neq_device_profile=%s\n",eq_device_name());
 struct eq_snapshot snapshot;if(!discover(&snapshot)){printf("eq_status=waiting_for_stable_route\nerror=%s\nsuccess=0\n",eq_discovery_error);return 5;}
 printf("eq_route_count=%u\neq_active_count=%u\neq_unknown_count=%u\n",snapshot.count+snapshot.unknown_speakers,snapshot.count,snapshot.unknown_speakers);
 for(u32 i=0;i<snapshot.count;i++){const struct eq_route *r=&snapshot.routes[i];print_monitor_route(i,r->session_id,eq_profile(r->profile)->name,stream_key(&r->sgkv),0,r->media,r->device_media);}
 for(u32 i=0;i<snapshot.unknown_speakers;i++){const struct eq_rejected_route *r=&snapshot.rejected[i];const struct dmg_eq_profile *p=r->profile_known?eq_profile(r->profile):0;print_monitor_route(snapshot.count+i,r->session_id,p?p->name:"unknown",r->stream,r->reasons,r->media,r->device_media);}
 const char *status=snapshot.unknown_speakers?(snapshot.count?"mixed_routes":"unsupported_active_route"):(snapshot.count?"routes_supported":"idle");
 printf("eq_status=%s\nerror=none\nsuccess=1\n",status);fflush(0);return 0;
}
static void print_rejected_routes(const struct eq_snapshot *snapshot){
 for(u32 i=0;i<snapshot->unknown_speakers;i++){
  const struct eq_rejected_route *r=&snapshot->rejected[i];
  printf("json={\"op\":\"unsupported_route\",\"session\":%u,\"reason_flags\":%u,\"source_rate\":%u,\"source_channels\":%u,\"source_format\":%u,\"source_data_format\":%u,\"device_rate\":%u,\"device_channels\":%u,\"device_format\":%u,\"device_data_format\":%u}\n",r->session_id,r->reasons,r->media[0],r->media[1],r->media[2],r->media[3],r->device_media[0],r->device_media[1],r->device_media[2],r->device_media[3]);
 }
}
static int fail_route(const char *error){eq_error=error;failed_count++;return 0;}
static int run_route(const struct eq_snapshot *snapshot,const struct eq_route *route,eq_get_fn get,eq_set_fn set,int mode,const struct eq_spec *desired){
 const struct eq_identity *id=&snapshot->id;
 struct eq_state current,again,target;struct eq_spec source;struct eq_plan plan;u32 position;
 struct eq_record *record=find_record(id,route);if(record && record->reserved!=eq_factory_flags)return fail_route("factory_profile_changed_reboot_required");
 if(!get_state(id,route,get,&current))return fail_route(eq_io_fatal?"memory_canary":"parameter_read_or_route_changed");
 int known=known_state(route,&current,record,&source,&plan,&position);
 if(!known && (!record || !record->blocked) && alias_state(snapshot,route,&current,&source))known=1;
 if(!known){unknown_count++;return fail_route("unknown_parameter_state");}
 struct eq_spec baseline={0};struct eq_state original;if(!build_state(route->profile,&baseline,&original))return fail_route("profile_invalid");int modified=!state_equal(&current,&original);if(modified)modified_count++;if(source.kind==2 || source.kind==3)pilot_active++;
 printf("json={\"op\":\"state\",\"session\":%u,\"path\":\"%s\",\"known\":%d,\"kind\":%u,\"modified\":%s,\"pending\":%s}\n",route->session_id,eq_profile(route->profile)->name,known,source.kind,modified?"true":"false",record&&record->pending?"true":"false");
 if(!mode){if(!modified && record)memset(record,0,sizeof(*record));return 1;}
 if(!build_state(route->profile,desired,&target))return fail_route("invalid_desired_configuration");
 if(state_equal(&current,&target)){
  if(record && desired->kind && !record->pending && !record->blocked && !record->restore_pending && spec_equal(&record->target,desired))return 1;
  if(!record && desired->kind)record=new_record(id,route);
  if(desired->kind && !record)return fail_route("journal_capacity");
  if(record){if(!desired->kind)memset(record,0,sizeof(*record));else{record->source=record->target=*desired;record->pending=record->blocked=record->restore_pending=record->restore_from_step=0;}if(!journal_save())return fail_route("journal_commit_failed");}return 1;
 }
 if(record && record->blocked && mode!=2)return fail_route("previous_transaction_failed_use_off_to_restore");
 if(!get_state(id,route,get,&again) || !state_equal(&current,&again))return fail_route(eq_io_fatal?"memory_canary":"prewrite_state_changed");
 if(known==2){
  if(!record)return fail_route("missing_pending_journal");
  if(record->restore_pending){/* Complete a previously requested restore before a new curve. */}
  else if(!desired->kind){record->restore_pending=1;record->restore_from_step=position;struct eq_state start=plan.state[position];if(!make_plan(&start,&original,1,&plan))return fail_route("restore_plan_invalid");position=0;}
  else if(!spec_equal(desired,&record->target))return fail_route("pending_previous_curve_use_off_to_restore");
 }else{
  if(!record)record=new_record(id,route);if(!record)return fail_route("journal_capacity");record->source=source;record->target=*desired;record->pending=1;record->restore_pending=record->restore_from_step=0;
  if(!make_plan(&current,&target,desired->kind==0,&plan))return fail_route("plan_invalid");position=0;
 }
 /* A crash, alarm or corrupted-memory exit leaves a durable blocked intent.
  * Only an explicit restore may recover that known state; polling cannot retry. */
 record->blocked=1;if(!journal_save())return fail_route("journal_write_ahead_failed");
 int touched=0;for(u32 i=position;i<plan.count;i++){
  if(!get_state(id,route,get,&again) || !state_equal(&again,&plan.state[i])){record->blocked=1;if(!eq_io_fatal)journal_save();return fail_route(eq_io_fatal?"memory_canary":"transition_prewrite_changed");}
  int rc=set_one(id,route,set,plan.index[i],&plan.state[i+1].param[plan.index[i]]);touched=1;
  if(eq_io_fatal)return fail_route("memory_canary_state_uncertain");
  int valid=get_state(id,route,get,&again) && state_equal(&again,&plan.state[i+1]);
  if(rc || !valid){record->blocked=1;if(!eq_io_fatal)journal_save();if(touched)changed_count++;return fail_route(eq_io_fatal?"memory_canary_state_uncertain":"set_or_readback_failed");}
 }
 if(touched)changed_count++;
 if((source.kind==2 || source.kind==3) && pilot_active)pilot_active--;
 int restored=record->restore_pending || record->target.kind==0;
 if(restored){memset(record,0,sizeof(*record));if(modified && modified_count)modified_count--;}
 else {record->source=record->target;record->pending=record->blocked=record->restore_pending=record->restore_from_step=0;if(!modified)modified_count++;}
 if(!journal_save())return fail_route("journal_commit_failed");return 1;
}
static void print_result(int supported,int success,const char *status){
 printf("eq_supported=%d\neq_active_count=%u\neq_changed_count=%u\neq_waiting_count=%u\neq_unknown_count=%u\neq_modified_count=%u\neq_pilot_active=%u\neq_restore_pending_count=%u\neq_paths=",supported,active_count,changed_count,active_count?0:1,unknown_count,modified_count,pilot_active,restore_pending_count);
 int comma=0;for(u32 i=0;i<EQ_PROFILE_COUNT;i++)if(paths_mask&(1U<<i)){printf("%s%s",comma?",":"",eq_profile(i)->name);comma=1;}printf("\neq_device_profile=%s\neq_factory_flags=%u\neq_status=%s\nerror=%s\nsuccess=%d\n",eq_device_name(),eq_factory_flags,status,eq_error,success);fflush(0);
}
static int signed_integer(const char *text,int minimum,int maximum,int *out){
 int sign=1;const char *p=text;if(*p=='-'){sign=-1;p++;}u64 magnitude;
 if(!decimal(p,&magnitude) || magnitude>2147483647U || (p[0]=='0'&&p[1]) || (sign<0&&!magnitude))return 0;
 int value=sign*(int)magnitude;if(value<minimum || value>maximum)return 0;*out=value;return 1;
}
/* One ten-band setting: preamp mode, level and ten half-dB gains. A flat
 * setting (no gain, and Auto or Manual 0) is the factory baseline, kind 0. */
static int parse_ten_band(char **argv,struct eq_spec *desired){
 memset(desired,0,sizeof(*desired));desired->kind=4;
 if(!strcmp(argv[0],"auto"))desired->headroom_mode=0;
 else if(!strcmp(argv[0],"manual"))desired->headroom_mode=1;
 else {eq_error="headroom_mode_must_be_auto_or_manual";return 0;}
 if(!signed_integer(argv[1],-48,0,&desired->preamp_half_db)){eq_error="preamp_half_db_must_be_minus48_to0";return 0;}
 int nonzero=0;for(u32 i=0;i<DMG_EQ_V2_BAND_COUNT;i++){if(!signed_integer(argv[i+2],-12,12,&desired->gain[i])){eq_error="gains_half_db_must_be_minus12_to12";return 0;}nonzero|=desired->gain[i];}
 if(!nonzero && (!desired->headroom_mode || !desired->preamp_half_db))memset(desired,0,sizeof(*desired));return 1;
}
static int parse_arguments(int argc,char **argv,int *mode,struct eq_spec *desired){
 *mode=0;memset(desired,0,sizeof(*desired));
 if(argc==2 && !strcmp(argv[1],"--inspect"))return 1;
 if(argc==2 && !strcmp(argv[1],"--restore")){*mode=2;return 1;}
 if(argc==7 && !strcmp(argv[1],"--apply")){
  *mode=1;int nonzero=0;for(int i=0;i<5;i++){const char *p=argv[i+2];int sign=1;if(*p=='-'){sign=-1;p++;}u64 v;if(!decimal(p,&v) || v>6){eq_error="gains_must_be_integers_minus6_to6";return 0;}desired->gain[i]=sign*(int)v;nonzero|=desired->gain[i];}desired->kind=nonzero?1:0;return 1;
 }
 if(argc==4+DMG_EQ_V2_BAND_COUNT && !strcmp(argv[1],"--apply-v2")){
  *mode=1;return parse_ten_band(argv+2,desired);
 }
 eq_error="expected_inspect_apply_five_gains_apply_v2_or_restore";return 0;
}
/* Every request becomes one setting per path group. --apply-v3 carries three
 * ten-band settings in group order (primary, ULL, media); every older request
 * uses its single setting for all groups, exactly as before. */
static int parse_request(int argc,char **argv,int *mode,struct eq_spec *desired){
 memset(desired,0,EQ_GROUP_COUNT*sizeof(*desired));
 if(argc>1 && !strcmp(argv[1],"--apply-v3")){
  *mode=0;
  if(argc!=2+EQ_GROUP_COUNT*(2+DMG_EQ_V2_BAND_COUNT)){eq_error="apply_v3_expects_mode_level_and_ten_gains_for_three_paths";return 0;}
  for(u32 group=0;group<EQ_GROUP_COUNT;group++)if(!parse_ten_band(argv+2+group*(2+DMG_EQ_V2_BAND_COUNT),&desired[group])){memset(desired,0,EQ_GROUP_COUNT*sizeof(*desired));return 0;}
  *mode=1;return 1;
 }
 if(!parse_arguments(argc,argv,mode,&desired[0]))return 0;
 for(u32 group=1;group<EQ_GROUP_COUNT;group++)desired[group]=desired[0];return 1;
}
/* A route only ever receives the setting of its own path group. */
static void run_routes(const struct eq_snapshot *snapshot,eq_get_fn get,eq_set_fn set,int mode,const struct eq_spec *desired){
 for(u32 i=0;i<snapshot->count;i++){
  u32 profile=snapshot->routes[i].profile,group=eq_profile_group(profile);
  if(group>=EQ_GROUP_COUNT || !eq_profile_allowed(profile)){fail_route("route_without_path_group");continue;}
  paths_mask|=1U<<profile;run_route(snapshot,&snapshot->routes[i],get,set,mode,&desired[group]);if(eq_io_fatal)break;
  print_factory_modules(&snapshot->id,&snapshot->routes[i],get);if(eq_io_fatal)break;
 }
}
static const char *request_status(int mode,int any_setting){
 return failed_count?"partial_or_blocked":unknown_count?"unsupported_active_route":mode && !any_setting && restore_pending_count?"restore_pending":!active_count?"waiting":mode==0?"checked":any_setting?"applied":"restored";
}
static int eq_main(int argc,char **argv,char **envp){
 (void)envp;int mode=0;struct eq_spec desired[EQ_GROUP_COUNT];
 if(argc==2 && !strcmp(argv[1],"--routes"))return monitor_routes();
 if(!parse_request(argc,argv,&mode,desired)){print_result(0,0,"invalid_arguments");return 2;}
 /* "Applied" means at least one path group has a setting; with none, the request restores. */
 int any_setting=0;for(u32 group=0;group<EQ_GROUP_COUNT;group++)any_setting|=desired[group].kind!=0;
 alarm(45);if(!support_guard()){eq_error="unsupported_profile_or_libraries";print_result(0,0,"unsupported");return 3;}
 if(!journal_open(mode!=0)){eq_error="journal_or_lock_unavailable";print_result(1,0,"blocked");if(eq_directory>=0)close(eq_directory);return 4;}
 struct eq_snapshot snapshot;if(!discover(&snapshot)){eq_error=eq_discovery_error;print_result(1,0,"waiting_for_stable_route");close(eq_directory);return 5;}active_count=snapshot.count;unknown_count=snapshot.unknown_speakers;print_rejected_routes(&snapshot);
 if(!journal_lifecycle(&snapshot,mode!=0,&restore_pending_count)){eq_error=eq_journal_factory_mismatch?"factory_profile_changed_reboot_required":"journal_lifecycle_failed";print_result(1,0,"blocked");close(eq_directory);return 4;}
 journal_follow_reconnects(&snapshot);
 void *lib=0;eq_get_fn get=0;eq_set_fn set=0;if(active_count){lib=dlopen("/vendor/lib64/libagmclient.so",2);if(lib){get=(eq_get_fn)dlsym(lib,"agm_session_get_params");if(mode)set=(eq_set_fn)dlsym(lib,"agm_session_set_params");}if(!get || (mode&&!set)){eq_error="client_symbols_unavailable";print_result(1,0,"blocked");close(eq_directory);return 6;}}
 run_routes(&snapshot,get,set,mode,desired);
 restore_pending_count=0;for(u32 i=0;i<EQ_JOURNAL_RECORDS;i++)if(eq_journal.record[i].used)restore_pending_count++;
 if(!eq_io_fatal && !support_guard()){eq_error="profile_or_libraries_changed";failed_count++;}
 int success=!failed_count && !unknown_count;const char *status=request_status(mode,any_setting);
 if(unknown_count && !failed_count)eq_error="unsupported_active_speaker_route";print_result(1,success,status);close(eq_directory);return success?0:7;
}
#ifndef DMG_EQ_HOST_TEST
__attribute__((used)) static void eq_start(void *raw){static const void *structors[4]={0,0,0,0};__libc_init(raw,0,eq_main,structors);}
__asm__(".text; .global _start; .type _start,%function; _start: bti j; mov x29,#0; mov x30,#0; mov x0,sp; b eq_start; .size _start, .-_start");
__asm__(".section .tdata,\"awT\",@progbits\n.p2align 6\n.text\n.reloc 0, R_AARCH64_NONE, .tdata\n");
#endif
