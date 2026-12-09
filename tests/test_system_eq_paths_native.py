"""Host-only checks that per-path settings reach only the routes of their group. No ADB."""
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]

HARNESS = r'''
#define _GNU_SOURCE
#define DMG_EQ_HOST_TEST
#define DMG_EQ_TEST_TRANSPORT
#include "EQ_NATIVE_SOURCE"
#define GROUP_ARGS (2+DMG_EQ_V2_BAND_COUNT)
#define V3_ARGC (2+EQ_GROUP_COUNT*GROUP_ARGS)
static struct eq_state actual[EQ_MAX_ROUTES];
static struct eq_snapshot snap;
static int saves,sets_by_route[EQ_MAX_ROUTES],foreign;
int eq_test_guard(const struct eq_identity *id,const struct eq_route *r,int cache){(void)id;(void)r;return cache;}
int eq_test_journal_save(void){saves++;return 1;}
static int route_of(u32 sid){for(u32 i=0;i<snap.count;i++)if(snap.routes[i].session_id==sid)return (int)i;return -1;}
static int get_mock(u32 sid,void *data,size_t total){
 struct eq_apm *h=data;int route=route_of(sid);u32 index=4;for(u32 i=0;i<4;i++)if(h->pid==dmg_eq_pids[i])index=i;
 /* The read-only factory module reads (expander, Media gain) are answered as unreadable here. */
 if(route>=0 && (h->pid==EQ_FACTORY_MBDRC_CONFIG || h->pid==EQ_FACTORY_GAIN_VALUE)){u32 e,g;eq_factory_modules(snap.routes[route].profile,&e,&g);if(h->miid!=e && h->miid!=g)foreign++;return -92;}
 if(route<0 || index==4 || h->miid!=eq_profile(snap.routes[route].profile)->miid || total!=16+((h->size+7)&~7U)){foreign++;return -90;}
 h->size=actual[route].param[index].size;h->error=0;memcpy((unsigned char *)data+16,actual[route].param[index].data,h->size);return 0;
}
static int set_mock(u32 sid,void *data,size_t total){
 struct eq_apm *h=data;int route=route_of(sid);u32 index=4;for(u32 i=0;i<4;i++)if(h->pid==dmg_eq_pids[i])index=i;
 /* A write addressed with another route's module, or to pregain, is a test failure. */
 if(route<0 || index==4 || index==2 || h->miid!=eq_profile(snap.routes[route].profile)->miid || total!=16+((h->size+7)&~7U) || !saves){foreign++;return -91;}
 sets_by_route[route]++;value_set(&actual[route].param[index],(unsigned char *)data+16,h->size);return 0;
}
#define CHECK(x) do{if(!(x)){fprintf(stderr,"FAILED line %d: %s\n",__LINE__,#x);return __LINE__;}}while(0)
static void clear_counters(void){saves=foreign=0;memset(sets_by_route,0,sizeof(sets_by_route));active_count=changed_count=unknown_count=modified_count=pilot_active=failed_count=paths_mask=restore_pending_count=0;eq_error="none";}
/* One active route for every profile of the selected device, all at factory state. */
static int reset(u32 device){
 eq_device=device;eq_factory_flags=0;eq_io_fatal=0;memset(&eq_journal,0,sizeof(eq_journal));memset(&snap,0,sizeof(snap));
 snap.id.pid=44;snap.id.ticks=700;strcpy(snap.id.boot,"fixture-boot");
 struct eq_spec zero={0};
 for(u32 profile=0;profile<EQ_PROFILE_COUNT;profile++){
  if(!eq_profile_allowed(profile))continue;u32 i=snap.count++;
  snap.routes[i].profile=profile;snap.routes[i].session_id=200+i;snap.routes[i].session=0x1000+0x100*i;snap.routes[i].graph=0x2000+0x100*i;snap.routes[i].handle=0x3000+0x100*i;
  snap.presence[snap.presence_count++]=(struct eq_presence){200+i,3,1,0,0x1000+0x100*i,0x2000+0x100*i};
  if(!build_state(profile,&zero,&actual[i]))return 0;
 }
 clear_counters();return 1;
}
static int routes_match(const struct eq_spec *desired){
 for(u32 i=0;i<snap.count;i++){struct eq_state expected;u32 group=eq_profile_group(snap.routes[i].profile);
  if(group>=EQ_GROUP_COUNT || !build_state(snap.routes[i].profile,&desired[group],&expected) || !state_equal(&actual[i],&expected))return 0;
  struct eq_record *record=find_record(&snap.id,&snap.routes[i]);
  if(desired[group].kind){if(!record || record->pending || record->blocked || !spec_equal(&record->target,&desired[group]) || !spec_equal(&record->source,&desired[group]))return 0;}
  else if(record)return 0;
 }return 1;
}
static u32 sets_in_group(u32 group){u32 n=0;for(u32 i=0;i<snap.count;i++)if(eq_profile_group(snap.routes[i].profile)==group)n+=(u32)sets_by_route[i];return n;}
static u32 routes_in_group(u32 group){u32 n=0;for(u32 i=0;i<snap.count;i++)if(eq_profile_group(snap.routes[i].profile)==group)n++;return n;}
static int device_checks(u32 device){
 /* The group of every profile follows from its released name. */
 CHECK(reset(device));u32 seen[EQ_GROUP_COUNT]={0};
 for(u32 i=0;i<snap.count;i++){u32 profile=snap.routes[i].profile,group=eq_profile_group(profile);const char *name=eq_profile(profile)->name;
  CHECK(group<EQ_GROUP_COUNT);seen[group]++;
  if(!strcmp(name,"primary"))CHECK(group==EQ_GROUP_PRIMARY);
  else if(!strncmp(name,"ull",3))CHECK(group==EQ_GROUP_ULL && eq_profile_is_ull(profile));
  else {CHECK(!strncmp(name,"media_",6));CHECK(group==EQ_GROUP_MEDIA);}
 }
 CHECK(seen[EQ_GROUP_PRIMARY]==1 && seen[EQ_GROUP_ULL]==2 && seen[EQ_GROUP_MEDIA]==(device==EQ_DEVICE_EVO0708?3U:1U));
 struct eq_spec flat[EQ_GROUP_COUNT];memset(flat,0,sizeof(flat));
 struct eq_spec three[EQ_GROUP_COUNT]={{4,{12,0,0,0,0,0,0,0,0,-12},0,0},{4,{-4,-3,-2,-1,0,1,2,3,4,5},1,-9},{4,{0,0,6,6,0,0,-6,-6,0,0},0,-20}};
 for(u32 a=0;a<EQ_GROUP_COUNT;a++)for(u32 b=a+1;b<EQ_GROUP_COUNT;b++)CHECK(!spec_equal(&three[a],&three[b]));
 /* Inspect changes nothing. */
 run_routes(&snap,get_mock,set_mock,0,three);CHECK(!failed_count && !saves && !foreign && routes_match(flat));
 /* Three different settings: each route gets exactly its own group's bytes. */
 clear_counters();run_routes(&snap,get_mock,set_mock,1,three);
 CHECK(!failed_count && !unknown_count && !foreign && routes_match(three));
 for(u32 group=0;group<EQ_GROUP_COUNT;group++)CHECK(sets_in_group(group)>=routes_in_group(group));
 for(u32 i=0;i<snap.count;i++)for(u32 j=0;j<snap.count;j++){
  /* A route never holds another group's setting. */
  u32 gi=eq_profile_group(snap.routes[i].profile),gj=eq_profile_group(snap.routes[j].profile);struct eq_state other;
  if(gi!=gj){CHECK(build_state(snap.routes[i].profile,&three[gj],&other));CHECK(!state_equal(&actual[i],&other));}
 }
 active_count=snap.count;CHECK(!strcmp(request_status(1,1),"applied"));
 /* The same request again writes and saves nothing. */
 clear_counters();run_routes(&snap,get_mock,set_mock,1,three);CHECK(!failed_count && !saves && !foreign);for(u32 i=0;i<snap.count;i++)CHECK(!sets_by_route[i]);
 /* Changing one group touches only that group's routes. */
 for(u32 changed=0;changed<EQ_GROUP_COUNT;changed++){
  struct eq_spec next[EQ_GROUP_COUNT];memcpy(next,three,sizeof(next));next[changed].gain[4]=next[changed].gain[4]==7?-7:7;
  clear_counters();run_routes(&snap,get_mock,set_mock,1,next);CHECK(!failed_count && !foreign && routes_match(next));
  for(u32 group=0;group<EQ_GROUP_COUNT;group++)CHECK(group==changed?sets_in_group(group)==routes_in_group(group):!sets_in_group(group));
  clear_counters();run_routes(&snap,get_mock,set_mock,1,three);CHECK(!failed_count && routes_match(three));
 }
 /* A flat group restores only its own routes to the exact factory state and
  * gives up their journal ownership; the other groups stay applied. */
 for(u32 off=0;off<EQ_GROUP_COUNT;off++){
  struct eq_spec partial[EQ_GROUP_COUNT];memcpy(partial,three,sizeof(partial));memset(&partial[off],0,sizeof(partial[off]));
  clear_counters();run_routes(&snap,get_mock,set_mock,1,partial);CHECK(!failed_count && !foreign && routes_match(partial));
  for(u32 group=0;group<EQ_GROUP_COUNT;group++)CHECK(group==off?sets_in_group(group)>=routes_in_group(group):!sets_in_group(group));
  u32 owned=0;for(u32 i=0;i<EQ_JOURNAL_RECORDS;i++)owned+=eq_journal.record[i].used;CHECK(owned==snap.count-routes_in_group(off));
  /* Some group still has a setting: this is an applied request, never a restore. */
  active_count=snap.count;restore_pending_count=owned;CHECK(!strcmp(request_status(1,1),"applied"));
  clear_counters();run_routes(&snap,get_mock,set_mock,1,three);CHECK(!failed_count && routes_match(three));
 }
 /* Every group flat restores everything, as does an explicit restore. */
 clear_counters();run_routes(&snap,get_mock,set_mock,1,flat);CHECK(!failed_count && !foreign && routes_match(flat));
 for(u32 i=0;i<EQ_JOURNAL_RECORDS;i++)CHECK(!eq_journal.record[i].used);
 active_count=snap.count;CHECK(!strcmp(request_status(1,0),"restored"));
 clear_counters();run_routes(&snap,get_mock,set_mock,1,three);CHECK(routes_match(three));
 clear_counters();run_routes(&snap,get_mock,set_mock,2,flat);CHECK(!failed_count && !foreign && routes_match(flat));
 /* A failed group does not stop the others, and is reported. */
 CHECK(reset(device));actual[snap.count-1].param[2].data[12]^=1;
 run_routes(&snap,get_mock,set_mock,1,three);CHECK(failed_count==1 && unknown_count==1 && !sets_by_route[snap.count-1]);
 for(u32 i=0;i+1<snap.count;i++){struct eq_state expected;CHECK(build_state(snap.routes[i].profile,&three[eq_profile_group(snap.routes[i].profile)],&expected) && state_equal(&actual[i],&expected));}
 CHECK(!strcmp(request_status(1,1),"partial_or_blocked"));
 /* A profile outside the device's table has no group and is never written. */
 CHECK(reset(device));snap.routes[0].profile=device==EQ_DEVICE_EVO0708?EQ_DMG_PROFILE_BASE:0;
 run_routes(&snap,get_mock,set_mock,1,three);CHECK(failed_count==1 && !sets_by_route[0] && !strcmp(eq_error,"route_without_path_group"));
 CHECK(reset(device));snap.routes[0].profile=EQ_PROFILE_COUNT;
 run_routes(&snap,get_mock,set_mock,1,three);CHECK(failed_count==1 && !sets_by_route[0] && !(paths_mask&~((1U<<EQ_PROFILE_COUNT)-1)));
 return 0;
}
static int status_checks(void){
 clear_counters();CHECK(!strcmp(request_status(0,0),"waiting"));
 active_count=1;CHECK(!strcmp(request_status(0,0),"checked"));CHECK(!strcmp(request_status(1,1),"applied"));CHECK(!strcmp(request_status(1,0),"restored"));CHECK(!strcmp(request_status(2,0),"restored"));
 restore_pending_count=2;CHECK(!strcmp(request_status(1,0),"restore_pending"));CHECK(!strcmp(request_status(2,0),"restore_pending"));CHECK(!strcmp(request_status(1,1),"applied"));CHECK(!strcmp(request_status(0,0),"checked"));
 unknown_count=1;CHECK(!strcmp(request_status(1,1),"unsupported_active_route"));failed_count=1;CHECK(!strcmp(request_status(1,1),"partial_or_blocked"));
 clear_counters();return 0;
}
static int parser_checks(void){
 char *args[V3_ARGC]={"eq","--apply-v3",
  "auto","0","12","-12","1","-1","2","-2","3","-3","0","4",
  "manual","-48","-4","-3","-2","-1","0","1","2","3","4","5",
  "manual","-1","0","0","0","0","0","0","0","0","0","0"};
 int mode=9;struct eq_spec parsed[EQ_GROUP_COUNT];
 CHECK(V3_ARGC==38 && EQ_GROUP_COUNT==3);
 CHECK(parse_request(V3_ARGC,args,&mode,parsed) && mode==1);
 CHECK(parsed[0].kind==4 && !parsed[0].headroom_mode && !parsed[0].preamp_half_db && parsed[0].gain[0]==12 && parsed[0].gain[1]==-12 && parsed[0].gain[9]==4);
 CHECK(parsed[1].kind==4 && parsed[1].headroom_mode==1 && parsed[1].preamp_half_db==-48 && parsed[1].gain[0]==-4 && parsed[1].gain[9]==5);
 CHECK(parsed[2].kind==4 && parsed[2].headroom_mode==1 && parsed[2].preamp_half_db==-1 && !parsed[2].gain[0] && !parsed[2].gain[9]);
 for(u32 group=0;group<EQ_GROUP_COUNT;group++)CHECK(spec_valid(&parsed[group]));
 /* Flat groups are the factory baseline, independently of the others. */
 args[27]="0";CHECK(parse_request(V3_ARGC,args,&mode,parsed) && parsed[2].kind==0 && parsed[0].kind==4 && parsed[1].kind==4);
 args[26]="auto";args[27]="-30";CHECK(parse_request(V3_ARGC,args,&mode,parsed) && parsed[2].kind==0 && !parsed[2].preamp_half_db);
 args[26]="manual";args[27]="-1";
 /* Every one of the 36 values is validated; a bad one rejects the whole request. */
 const char *bad_numbers[]={"13","-13","-0","00","01","+1","1.5","","-","999999999999999999","auto"};
 for(u32 group=0;group<EQ_GROUP_COUNT;group++){
  u32 base=2+group*GROUP_ARGS;char *saved=args[base];
  const char *bad_modes[]={"Auto","manual ","0","","-1"};
  for(u32 i=0;i<sizeof(bad_modes)/sizeof(bad_modes[0]);i++){args[base]=(char *)bad_modes[i];mode=9;CHECK(!parse_request(V3_ARGC,args,&mode,parsed) && mode==0);for(u32 g=0;g<EQ_GROUP_COUNT;g++)CHECK(!parsed[g].kind && !parsed[g].gain[0]);}
  args[base]=saved;saved=args[base+1];
  const char *bad_levels[]={"-49","1","-0","00","","x"};
  for(u32 i=0;i<sizeof(bad_levels)/sizeof(bad_levels[0]);i++){args[base+1]=(char *)bad_levels[i];CHECK(!parse_request(V3_ARGC,args,&mode,parsed) && mode==0);}
  args[base+1]=saved;
  for(u32 band=0;band<DMG_EQ_V2_BAND_COUNT;band++){saved=args[base+2+band];
   for(u32 i=0;i<sizeof(bad_numbers)/sizeof(bad_numbers[0]);i++){args[base+2+band]=(char *)bad_numbers[i];CHECK(!parse_request(V3_ARGC,args,&mode,parsed) && mode==0);}
   args[base+2+band]=saved;}
 }
 CHECK(parse_request(V3_ARGC,args,&mode,parsed) && mode==1);
 /* Exactly 36 values: no shorter or longer form is accepted. */
 char *longer[V3_ARGC+1];memcpy(longer,args,sizeof(args));longer[V3_ARGC]="0";
 CHECK(!parse_request(V3_ARGC-1,args,&mode,parsed));CHECK(!parse_request(V3_ARGC+1,longer,&mode,parsed));CHECK(!parse_request(14,args,&mode,parsed));CHECK(!parse_request(2,args,&mode,parsed));
 CHECK(!strcmp(eq_error,"apply_v3_expects_mode_level_and_ten_gains_for_three_paths"));
 /* The single-setting parser itself does not know the three-path form. */
 struct eq_spec single;CHECK(!parse_arguments(V3_ARGC,args,&mode,&single));
 /* Older requests keep one setting for every group. */
 char *v2[]={"eq","--apply-v2","manual","-7","12","-12","1","-1","2","-2","3","-3","0","4"};
 CHECK(parse_request(14,v2,&mode,parsed) && mode==1 && parsed[0].kind==4 && parsed[0].preamp_half_db==-7 && spec_equal(&parsed[0],&parsed[1]) && spec_equal(&parsed[0],&parsed[2]));
 CHECK(parse_arguments(14,v2,&mode,&single) && spec_equal(&single,&parsed[0]));
 char *v1[]={"eq","--apply","4","4","-2","-2","-2"};
 CHECK(parse_request(7,v1,&mode,parsed) && mode==1 && parsed[0].kind==1 && spec_equal(&parsed[0],&parsed[1]) && spec_equal(&parsed[0],&parsed[2]));
 char *restore[]={"eq","--restore"},*inspect[]={"eq","--inspect"},*unknown[]={"eq","--apply-v4"};
 CHECK(parse_request(2,restore,&mode,parsed) && mode==2 && !parsed[0].kind && !parsed[1].kind && !parsed[2].kind);
 CHECK(parse_request(2,inspect,&mode,parsed) && mode==0 && !parsed[0].kind && !parsed[1].kind && !parsed[2].kind);
 CHECK(!parse_request(2,unknown,&mode,parsed));
 return 0;
}
int main(void){
 int rc=parser_checks();if(rc)return rc;rc=status_checks();if(rc)return rc;
 rc=device_checks(EQ_DEVICE_EVO0708);if(rc)return rc;rc=device_checks(EQ_DEVICE_DMG0708);if(rc)return rc;rc=device_checks(EQ_DEVICE_DMG0303);if(rc)return rc;
 CHECK(eq_profile_group(EQ_PROFILE_COUNT)==EQ_GROUP_COUNT && eq_profile_group(0xffffffffU)==EQ_GROUP_COUNT);
 puts("ALL_PATH_GROUP_CHECKS_PASSED");return 0;
}
'''


class NativePathGroups(unittest.TestCase):
    def test_each_route_receives_only_its_group_setting(self):
        with tempfile.TemporaryDirectory(prefix='dmg-eq-paths-') as directory:
            directory = Path(directory)
            source, binary = directory/'check.c', directory/'check'
            source.write_text(HARNESS.replace('EQ_NATIVE_SOURCE', str(ROOT/'tools/native/system_eq.c')))
            build = subprocess.run(['gcc', '-std=c11', '-O1', '-g', '-fsanitize=address,undefined',
                                    '-fno-omit-frame-pointer', '-Wall', '-Wextra', '-Wno-unused-function',
                                    str(source), '-ldl', '-o', str(binary)], capture_output=True, text=True)
            self.assertEqual(build.returncode, 0, build.stderr)
            result = subprocess.run([str(binary)], capture_output=True, text=True, timeout=60)
            self.assertEqual(result.returncode, 0, result.stderr + result.stdout[-3000:])
            self.assertTrue(result.stdout.endswith('ALL_PATH_GROUP_CHECKS_PASSED\n'))


if __name__ == '__main__':
    unittest.main()
