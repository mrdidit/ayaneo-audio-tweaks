"""Independent one-shot audition transaction review; no device operations."""
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
HARNESS = r'''
#define _GNU_SOURCE
#define DMG_EQ_HOST_TEST
#define DMG_EQ_TEST_TRANSPORT
#define ULL_AUDITION_TEST
#include "SOURCE"
static struct eq_snapshot snap;
static struct eq_state actual;
static struct ull_journal persisted;
static int app_off,guard_ok,save_ok,sets,gets,saves,corrupt_after_checkpoint,fail_set,fail_readback;
int eq_test_guard(const struct eq_identity *id,const struct eq_route *route,int cache){
 return guard_ok && cache && same_incarnation(id,route,&snap.id,&snap.routes[0]);
}
int eq_test_journal_save(void){return 0;}
int ull_test_app_off(void){return app_off;}
int ull_test_save(void){
 saves++;if(!save_ok || !ull_journal_valid(&ull_disk))return 0;persisted=ull_disk;
 if(ull_disk.blocked && corrupt_after_checkpoint==1)app_off=0;
 if(ull_disk.blocked && corrupt_after_checkpoint==2)actual.param[2].data[12]^=1;
 return 1;
}
static int get_mock(u32 sid,void *packet,size_t total){
 gets++;struct eq_apm *header=packet;u32 index=4;
 for(u32 i=0;i<4;i++)if(header->pid==dmg_eq_pids[i])index=i;
 if(index==4 || sid!=snap.routes[0].session_id || header->miid!=eq_profile(snap.routes[0].profile)->miid || total!=16+((header->size+7)&~7U))return -1;
 if(sets && fail_readback)return -2;
 memcpy((unsigned char *)packet+16,actual.param[index].data,actual.param[index].size);
 header->size=actual.param[index].size;header->error=0;return 0;
}
static int set_mock(u32 sid,void *packet,size_t total){
 struct eq_apm *header=packet;
 if(sid!=snap.routes[0].session_id || header->miid!=eq_profile(snap.routes[0].profile)->miid || header->pid!=dmg_eq_pids[3] || header->error || total!=16+((header->size+7)&~7U) || !persisted.blocked || !ull_journal_valid(&persisted))return -1;
 sets++;value_set(&actual.param[3],(unsigned char *)packet+16,header->size);
 return fail_set?-3:0;
}
#define CHECK(x) do{if(!(x)){fprintf(stderr,"independent audition failure line %d: %s\n",__LINE__,#x);return __LINE__;}}while(0)
static void reset(void){
 memset(&eq_journal,0,sizeof(eq_journal));memset(&ull_disk,0,sizeof(ull_disk));memset(&persisted,0,sizeof(persisted));memset(&snap,0,sizeof(snap));
 eq_device=EQ_DEVICE_EVO0708;eq_io_fatal=0;ull_error="none";
 snap.id.pid=42;snap.id.ticks=100;strcpy(snap.id.boot,"test-boot");snap.count=1;snap.presence_count=1;
 snap.routes[0].profile=1;snap.routes[0].session_id=125;snap.routes[0].session=0x1000;snap.routes[0].graph=0x2000;snap.routes[0].handle=0x3000;
 snap.presence[0]=(struct eq_presence){125,3,1,0,0x1000,0x2000};
 ull_state(1,ULL_FACTORY,&actual);app_off=guard_ok=save_ok=1;sets=gets=saves=corrupt_after_checkpoint=fail_set=fail_readback=0;
}
static int run(int mode){return ull_run(&snap,get_mock,set_mock,mode);}
int main(void){
 struct eq_state baseline;
 reset();baseline=actual;CHECK(run(ULL_INSPECT) && !sets && !saves && !ull_disk.used);
 CHECK(!run(ULL_REDUCED) && !sets && !saves);CHECK(!run(ULL_BYPASS) && !sets);
 CHECK(run(ULL_ARM) && !sets && saves==1 && ull_disk.used && !ull_disk.blocked);
 CHECK(!run(ULL_BYPASS) && !sets);CHECK(run(ULL_REDUCED) && sets==1 && !ull_disk.blocked);
 for(int i=0;i<3;i++)CHECK(value_equal(&actual.param[i],&baseline.param[i]));
 CHECK(actual.param[3].size==76 && !memcmp(actual.param[3].data+52,baseline.param[3].data+16,24));
 int before=sets;CHECK(run(ULL_REDUCED) && sets==before);
 CHECK(run(ULL_BYPASS) && sets==before+1);before=sets;
 CHECK(!run(ULL_REDUCED) && sets==before);CHECK(run(ULL_BYPASS) && sets==before);
 CHECK(run(ULL_RESTORE) && sets==before+1 && state_equal(&actual,&baseline));
 /* Fresh arming cannot swallow a user EQ curve or unmatched diagnostic state. */
 reset();struct eq_spec user={4,{1},1,0};CHECK(build_state(1,&user,&actual));CHECK(!run(ULL_ARM) && !sets && !saves);
 reset();ull_state(1,ULL_REDUCED,&actual);CHECK(!run(ULL_ARM) && !sets && !saves);CHECK(!run(ULL_RESTORE) && !sets);
 /* A durable uncertain intent permits explicit recovery from either endpoint. */
 for(int endpoint=0;endpoint<2;endpoint++){
  reset();CHECK(run(ULL_ARM));ull_disk.source=ULL_FACTORY;ull_disk.target=ULL_REDUCED;ull_disk.before=actual;ull_state(1,ULL_REDUCED,&ull_disk.after);ull_disk.blocked=1;persisted=ull_disk;
  if(endpoint)actual=ull_disk.after;CHECK(ull_journal_valid(&ull_disk));
  CHECK(!run(ULL_REDUCED) && !sets);CHECK(!run(ULL_BYPASS) && !sets);CHECK(!run(ULL_ARM) && !sets);
  CHECK(run(ULL_RESTORE) && sets==endpoint && ull_classify(1,&actual)==ULL_FACTORY && !ull_disk.blocked);
 }
 /* Failed SET/readback never cause a second write or retry. */
 for(int failure=0;failure<2;failure++){
  reset();CHECK(run(ULL_ARM));if(failure)fail_readback=1;else fail_set=1;
  CHECK(!run(ULL_REDUCED) && sets==1 && persisted.blocked);
  fail_readback=fail_set=0;ull_disk=persisted;CHECK(!run(ULL_REDUCED) && sets==1);CHECK(run(ULL_RESTORE) && sets==2);
 }
 /* App ownership/config or parameter changes abort, including after fsync. */
 for(int change=1;change<=2;change++){
  reset();CHECK(run(ULL_ARM));corrupt_after_checkpoint=change;CHECK(!run(ULL_REDUCED) && !sets && persisted.blocked);
 }
 reset();CHECK(run(ULL_ARM));save_ok=0;CHECK(!run(ULL_REDUCED) && !sets);
 reset();CHECK(run(ULL_ARM));guard_ok=0;CHECK(!run(ULL_REDUCED) && !sets);
 reset();CHECK(run(ULL_ARM));eq_journal.record[0].used=1;eq_journal.record[0].id=snap.id;eq_journal.record[0].route=snap.routes[0];CHECK(!run(ULL_REDUCED) && !sets);
 reset();CHECK(run(ULL_ARM));actual.param[2].data[12]^=1;CHECK(!run(ULL_RESTORE) && !sets);
 /* Paused is still alive; only proven closure retires without restoring. */
 reset();CHECK(run(ULL_ARM));CHECK(run(ULL_REDUCED));before=sets;snap.count=0;snap.presence[0].state=4;
 CHECK(!run(ULL_RESTORE) && sets==before && ull_disk.used);
 snap.presence[0].state=0;snap.presence[0].graph=0;CHECK(run(ULL_RESTORE) && sets==before && !ull_disk.used);
 /* A recreated graph cannot silently become the next listening stage. */
 reset();CHECK(run(ULL_ARM));CHECK(run(ULL_REDUCED));before=sets;
 snap.routes[0].graph=0x9000;snap.presence[0].graph=0x9000;ull_state(1,ULL_FACTORY,&actual);
 CHECK(!run(ULL_BYPASS) && sets==before && ull_disk.used);CHECK(run(ULL_INSPECT) && sets==before && ull_disk.used);
 CHECK(run(ULL_RESTORE) && sets==before && !ull_disk.used);CHECK(!run(ULL_REDUCED) && sets==before);CHECK(run(ULL_ARM) && sets==before);
 /* Changed route metadata within an existing graph also blocks audition. */
 reset();CHECK(run(ULL_ARM));snap.routes[0].handle++;CHECK(!run(ULL_REDUCED) && !sets);
 reset();CHECK(run(ULL_ARM));snap.count=2;CHECK(!run(ULL_REDUCED) && !sets);
 reset();CHECK(run(ULL_ARM));snap.unknown_speakers=1;CHECK(!run(ULL_REDUCED) && !sets);
 puts("INDEPENDENT_ULL_AUDITION_CHECKS_PASSED");return 0;
}
'''


class UllAuditionReview(unittest.TestCase):
    def test_order_checkpoint_recovery_and_route_lifecycle(self):
        source = ROOT/'diagnostics/system-eq-investigation/eq-ull-audition.c'
        with tempfile.TemporaryDirectory(prefix='ull-audition-review-') as folder:
            folder=Path(folder);c=folder/'test.c';binary=folder/'test'
            c.write_text(HARNESS.replace('"SOURCE"','"'+str(source)+'"'))
            subprocess.run(['gcc','-std=c11','-O1','-g','-fsanitize=address,undefined',
                            '-fno-omit-frame-pointer','-Wno-unused-function',str(c),'-ldl','-o',str(binary)],check=True)
            result=subprocess.run([str(binary)],capture_output=True,text=True,timeout=30)
            self.assertEqual(result.returncode,0,result.stderr+result.stdout[-5000:])
            self.assertIn('INDEPENDENT_ULL_AUDITION_CHECKS_PASSED',result.stdout)


if __name__=='__main__':unittest.main()
