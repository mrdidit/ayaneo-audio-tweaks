/* One-shot EVO0708 ULL factory-filter audition. Offline-built diagnostic only.
 * Reuses current native identity/discovery/GET/SET guards; CONFIG is the only
 * writable parameter. No playback, volume, app settings or graph operations.
 * Each CLI call performs at most one SET. Failure never retries or rolls back.
 */
#include "../../tools/native/eq_engine.h"
#include "eq-ull-audition-support.h"
#include "eq-ull-audition-fixtures.h"

enum { ULL_FACTORY=0, ULL_REDUCED=1, ULL_BYPASS=2, ULL_INSPECT=3, ULL_RESTORE=4, ULL_ARM=5, ULL_DIRECT_BYPASS=6 };
struct ull_journal {
 u32 magic,version,bytes,crc;
 u32 used,blocked,source,target;
 struct eq_identity id;
 struct eq_route route;
 struct eq_state baseline,before,after;
};
static struct ull_journal ull_disk;
static int ull_directory=-1,ull_operation=-1;
static const char *ull_error="none";
static const char *ull_name(int state){return state==ULL_FACTORY?"factory":state==ULL_REDUCED?"reduced":state==ULL_BYPASS?"bypass":"unknown";}
static int ull_fail(const char *message){ull_error=message;return 0;}
static int ull_profile(u32 profile){return eq_device==EQ_DEVICE_EVO0708 && (profile==1 || profile==2);}
static int ull_state(u32 profile,int kind,struct eq_state *out){
 struct eq_spec zero={0};if(!ull_profile(profile) || kind<0 || kind>ULL_BYPASS || !build_state(profile,&zero,out))return 0;
 if(kind==ULL_REDUCED)value_set(&out->param[3],ull_reduced_config,sizeof(ull_reduced_config));
 if(kind==ULL_BYPASS)value_set(&out->param[3],ull_bypass_config,sizeof(ull_bypass_config));
 return parameter_shape(3,out->param[3].data,out->param[3].size);
}
static int ull_classify(u32 profile,const struct eq_state *state){
 struct eq_state known;for(int kind=0;kind<=ULL_BYPASS;kind++)if(ull_state(profile,kind,&known) && state_equal(state,&known))return kind;return -1;
}
static int ull_journal_valid(const struct ull_journal *j){
 if(j->used>1 || j->blocked>1 || j->source>ULL_BYPASS || j->target>ULL_BYPASS)return 0;
 if(!j->used)return !j->blocked;
 if(!ull_profile(j->route.profile) || !memchr(j->id.boot,0,sizeof(j->id.boot)) || !j->id.pid || !j->id.ticks || !j->route.session || !j->route.graph)return 0;
 if(ull_classify(j->route.profile,&j->baseline)!=ULL_FACTORY || ull_classify(j->route.profile,&j->before)!=(int)j->source || ull_classify(j->route.profile,&j->after)!=(int)j->target)return 0;
 return j->blocked || (j->source==j->target && state_equal(&j->before,&j->after));
}
static int ull_load(void){
 memset(&ull_disk,0,sizeof(ull_disk));int fd=openat(ull_directory,"journal.bin",O_RDONLY|O_NOFOLLOW|O_CLOEXEC);if(fd<0)return eq_errno==2;
 if(!secure_fd(fd,0)){close(fd);return 0;}int ok=read_exact(fd,&ull_disk,sizeof(ull_disk));unsigned char extra;int more=(int)read(fd,&extra,1);close(fd);
 u32 sum=ull_disk.crc;ull_disk.crc=0;ok=ok && !more && ull_disk.magic==0x554c4c31 && ull_disk.version==1 && ull_disk.bytes==sizeof(ull_disk) && sum==crc32(&ull_disk,sizeof(ull_disk)) && ull_journal_valid(&ull_disk);ull_disk.crc=sum;return ok;
}
static int ull_save(void){
#ifdef ULL_AUDITION_TEST
 extern int ull_test_save(void);return ull_test_save();
#else
 if(!ull_journal_valid(&ull_disk))return 0;
 ull_disk.magic=0x554c4c31;ull_disk.version=1;ull_disk.bytes=sizeof(ull_disk);ull_disk.crc=0;ull_disk.crc=crc32(&ull_disk,sizeof(ull_disk));
 /* Fixed name within a locked, root-only directory. No following symlinks. */
 if(unlinkat(ull_directory,"journal.tmp",0) && eq_errno!=2)return 0;
 int fd=openat(ull_directory,"journal.tmp",O_WRONLY|O_CREAT|O_EXCL|O_NOFOLLOW|O_CLOEXEC,0600);if(fd<0)return 0;
 size_t offset=0;int ok=secure_fd(fd,0) && !fchmod(fd,0600);
 while(ok && offset<sizeof(ull_disk)){ssize_t n=write(fd,(unsigned char *)&ull_disk+offset,sizeof(ull_disk)-offset);if(n<=0)ok=0;else offset+=(size_t)n;}
 if(ok)ok=!fsync(fd);close(fd);if(!ok)return 0;
 return !renameat(ull_directory,"journal.tmp",ull_directory,"journal.bin") && !fsync(ull_directory);
#endif
}
static int ull_config_off(const char *raw,size_t size){
 /* Fail closed on absent, duplicate or malformed ownership keys. This does
  * not reinterpret stale enabled boot settings as permission to audition. */
 const char *names[]={"enabled=","restore_required=","restore_pending="};u32 seen[3]={0};
 if(!size || size>512 || raw[size-1]!='\n' || memchr(raw,0,size))return 0;
 for(size_t at=0;at<size;){size_t end=at;while(end<size && raw[end]!='\n')end++;if(end==size)return 0;
  for(u32 i=0;i<3;i++){size_t n=strlen(names[i]);if(end-at>=n && !memcmp(raw+at,names[i],n)){if(++seen[i]!=1 || end-at!=n+1 || raw[at+n]!='0')return 0;}}
  at=end+1;
 }return seen[0]==1 && seen[1]==1 && seen[2]==1;
}
static int ull_app_off(void){
#ifdef ULL_AUDITION_TEST
 extern int ull_test_app_off(void);return ull_test_app_off();
#else
 char raw[513];int fd=openat(eq_directory,"config",O_RDONLY|O_NOFOLLOW|O_CLOEXEC);if(fd<0 || !secure_fd(fd,0)){if(fd>=0)close(fd);return 0;}
 ssize_t n=read(fd,raw,sizeof(raw));unsigned char extra;ssize_t more=read(fd,&extra,1);close(fd);return n>0 && n<=512 && !more && ull_config_off(raw,(size_t)n);
#endif
}
static int ull_lock(void){
 /* Same order as app shell: operation.guard, then native journal directory. */
 int base=open("/data/adb/dmg_audio_fix",O_RDONLY|O_DIRECTORY|O_NOFOLLOW|O_CLOEXEC);if(base<0 || !secure_fd(base,1)){if(base>=0)close(base);return 0;}
 ull_operation=openat(base,"operation.guard",O_RDWR|O_NOFOLLOW|O_CLOEXEC);close(base);
 if(ull_operation<0 || !secure_fd(ull_operation,0) || flock(ull_operation,LOCK_EX|LOCK_NB))return 0;
 if(!journal_open(1) || !ull_app_off())return 0;
 ull_directory=open("/data/adb/dmg_audio_fix/ull-audition",O_RDONLY|O_DIRECTORY|O_NOFOLLOW|O_CLOEXEC);
 return ull_directory>=0 && secure_fd(ull_directory,1) && !flock(ull_directory,LOCK_EX|LOCK_NB) && ull_load();
}
static int ull_app_unowned(const struct eq_snapshot *snapshot){
 for(u32 i=0;i<EQ_JOURNAL_RECORDS;i++)if(eq_journal.record[i].used && record_alive(&eq_journal.record[i],snapshot))return 0;return 1;
}
static int ull_record_alive(const struct eq_snapshot *snapshot){
 struct eq_record record;memset(&record,0,sizeof(record));record.id=ull_disk.id;record.route=ull_disk.route;return record_alive(&record,snapshot);
}
static int ull_set_config(const struct eq_identity *id,const struct eq_route *route,eq_set_fn set,const struct eq_value *value){
 if(!ull_profile(route->profile) || !ull_disk.used || !ull_disk.blocked || !same_incarnation(id,route,&ull_disk.id,&ull_disk.route) || !ull_journal_valid(&ull_disk) || !value_equal(value,&ull_disk.after.param[3]) || !ull_app_off())return -1001;
 /* This wrapper is the sole mutation call site: always CONFIG, never enables
  * or pregain. The exact desired full state was saved durably first. */
 return set_one(id,route,set,3,value);
}
static int ull_run(const struct eq_snapshot *snapshot,eq_get_fn get,eq_set_fn set,int mode){
 if(!ull_app_off() || !ull_app_unowned(snapshot))return ull_fail("app_eq_enabled_pending_or_owned");
 if(ull_disk.used && !ull_record_alive(snapshot)){
  printf("ull_previous_graph_retired=1\n");
  if(mode==ULL_RESTORE){ull_disk.used=ull_disk.blocked=0;if(!ull_save())return ull_fail("retired_journal_commit_failed");printf("ull_result=previous_graph_gone_no_set\n");return 1;}
  if(mode!=ULL_INSPECT)return ull_fail("previous_graph_gone_explicit_restore_required");
 }
 if(snapshot->unknown_speakers || snapshot->count!=1 || !ull_profile(snapshot->routes[0].profile))return ull_fail("requires_exactly_one_known_evo_ull_speaker_route");
 const struct eq_route *route=&snapshot->routes[0];const struct eq_identity *id=&snapshot->id;
 int match=ull_disk.used && same_incarnation(id,route,&ull_disk.id,&ull_disk.route);
 if(ull_disk.used && !match && mode!=ULL_INSPECT)return ull_fail("pinned_route_changed_no_set");
 struct eq_state current,again,target;
 if(!get_state(id,route,get,&current))return ull_fail(eq_io_fatal?"memory_canary":"read_or_route_changed");
 int source=ull_classify(route->profile,&current);
 printf("ull_session=%u\null_profile=%s\null_state=%s\null_journal_match=%d\null_journal_blocked=%u\n",route->session_id,eq_profile(route->profile)->name,ull_name(source),match,ull_disk.blocked);
 if(source<0)return ull_fail("unknown_or_custom_eq_state_no_set");
 if(source!=ULL_FACTORY && !match)return ull_fail("modified_state_without_matching_journal_no_set");
 if(match && !state_equal(&current,&ull_disk.before) && !state_equal(&current,&ull_disk.after))return ull_fail("state_not_in_recorded_transaction_no_set");
 if(mode==ULL_INSPECT){printf("ull_result=inspected_no_set\n");return 1;}
 if(match && ull_disk.blocked && mode!=ULL_RESTORE)return ull_fail("previous_transaction_uncertain_explicit_restore_required");
 if(mode==ULL_ARM){
  if(source!=ULL_FACTORY)return ull_fail("arming_requires_factory_state_use_restore");
  if(!get_state(id,route,get,&again) || !state_equal(&current,&again))return ull_fail(eq_io_fatal?"memory_canary":"factory_reference_changed_no_arm");
  memset(&ull_disk,0,sizeof(ull_disk));ull_disk.used=1;ull_disk.id=*id;ull_disk.route=*route;ull_disk.baseline=ull_disk.before=ull_disk.after=current;
  if(!ull_save())return ull_fail("factory_reference_save_failed_no_set");printf("ull_result=factory_reference_armed_no_set\n");return 1;
 }
 if(!match && mode!=ULL_RESTORE)return ull_fail("factory_reference_not_armed_no_set");
 /* The original staged command retains its listening order. A separately
  * requested direct bypass starts from the freshly armed factory reference;
  * it never briefly applies the reduced filter. Recovery guards are identical. */
 int desired=mode==ULL_RESTORE?ULL_FACTORY:mode==ULL_DIRECT_BYPASS?ULL_BYPASS:mode;
 if(mode==ULL_DIRECT_BYPASS && source!=ULL_FACTORY && source!=ULL_BYPASS)return ull_fail("direct_bypass_requires_factory_reference");
 if(mode==ULL_BYPASS && source!=ULL_REDUCED && source!=ULL_BYPASS)return ull_fail("listen_to_reduced_before_bypass");
 if(mode==ULL_REDUCED && source==ULL_BYPASS)return ull_fail("restore_factory_before_reduced");
 if(!ull_state(route->profile,desired,&target))return ull_fail("fixture_invalid");
 if(mode==ULL_RESTORE && match)target=ull_disk.baseline;
 if(!get_state(id,route,get,&again) || !state_equal(&current,&again))return ull_fail(eq_io_fatal?"memory_canary":"prewrite_state_changed");
 if(state_equal(&current,&target)){
  if(match && mode==ULL_RESTORE){ull_disk.source=ull_disk.target=ULL_FACTORY;ull_disk.before=ull_disk.after=target;ull_disk.blocked=0;if(!ull_save())return ull_fail("restored_state_journal_commit_failed");}
  printf("ull_result=already_requested_state_no_set\n");return 1;
 }
 if(!match){memset(&ull_disk,0,sizeof(ull_disk));ull_disk.used=1;ull_disk.id=*id;ull_disk.route=*route;ull_disk.baseline=current;}
 ull_disk.source=(u32)source;ull_disk.target=(u32)desired;ull_disk.before=current;ull_disk.after=target;ull_disk.blocked=1;
 if(!ull_save())return ull_fail("write_ahead_journal_failed_no_set");
 /* Check again after fsync. ALSA/AGM has no atomic compare-and-set API. */
 if(!ull_app_off() || !get_state(id,route,get,&again) || !state_equal(&current,&again))return ull_fail(eq_io_fatal?"memory_canary":"checkpoint_prewrite_changed_no_set");
 int rc=ull_set_config(id,route,set,&target.param[3]);
 if(eq_io_fatal)return ull_fail("set_canary_state_uncertain_no_retry");
 int valid=get_state(id,route,get,&again) && state_equal(&again,&target);
 if(rc || !valid)return ull_fail(eq_io_fatal?"memory_canary_state_uncertain":"set_or_readback_uncertain_explicit_restore_required");
 ull_disk.source=ull_disk.target=(u32)desired;ull_disk.before=ull_disk.after=target;ull_disk.blocked=0;
 if(!ull_save())return ull_fail("state_verified_journal_commit_failed_use_restore");
 printf("ull_result=requested_state_verified\null_state=%s\n",ull_name(desired));return 1;
}
static int ull_arguments(int argc,char **argv,int *mode){
 if(argc!=2)return 0;const char *names[]={"--reduced","--bypass","--inspect","--restore","--arm-factory","--bypass-from-factory"};const int modes[]={ULL_REDUCED,ULL_BYPASS,ULL_INSPECT,ULL_RESTORE,ULL_ARM,ULL_DIRECT_BYPASS};
 for(u32 i=0;i<6;i++)if(!strcmp(argv[1],names[i])){*mode=modes[i];return 1;}return 0;
}
static int ull_main(int argc,char **argv,char **envp){
 (void)envp;int mode=ULL_INSPECT,ok=0;if(!ull_arguments(argc,argv,&mode)){printf("error=expected_inspect_arm_factory_reduced_bypass_bypass_from_factory_or_restore\nsuccess=0\n");return 2;}
 alarm(45);
 if(!support_guard() || eq_device!=EQ_DEVICE_EVO0708){ull_error="unsupported_evo0708_profile_or_libraries";goto done;}
 if(!ull_lock()){ull_error="app_lock_config_or_audition_journal_unavailable";goto done;}
 struct eq_snapshot snapshot;if(!discover(&snapshot)){ull_error=eq_discovery_error;goto done;}
 void *lib=dlopen("/vendor/lib64/libagmclient.so",2);if(!lib){ull_error="client_library_unavailable";goto done;}
 eq_get_fn get=(eq_get_fn)dlsym(lib,"agm_session_get_params");int mutate=mode==ULL_REDUCED || mode==ULL_BYPASS || mode==ULL_DIRECT_BYPASS || mode==ULL_RESTORE;eq_set_fn set=mutate?(eq_set_fn)dlsym(lib,"agm_session_set_params"):0;
 if(!get || (mutate && !set)){ull_error="client_symbols_unavailable";goto done;}
 ok=ull_run(&snapshot,get,set,mode);
 if(!eq_io_fatal && (!support_guard() || !ull_app_off())){ull_error="final_support_or_app_state_changed";ok=0;}
done:
 printf("error=%s\nsuccess=%d\n",ull_error,ok);fflush(0);if(ull_directory>=0)close(ull_directory);if(eq_directory>=0)close(eq_directory);if(ull_operation>=0)close(ull_operation);return ok?0:3;
}
#ifndef DMG_EQ_HOST_TEST
__attribute__((used)) static void ull_start(void *raw){static const void *structors[4]={0,0,0,0};__libc_init(raw,0,ull_main,structors);}
__asm__(".text; .global _start; .type _start,%function; _start: bti j; mov x29,#0; mov x30,#0; mov x0,sp; b ull_start; .size _start, .-_start");
__asm__(".section .tdata,\"awT\",@progbits\n.p2align 6\n.text\n.reloc 0, R_AARCH64_NONE, .tdata\n");
#endif
