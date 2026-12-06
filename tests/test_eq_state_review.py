"""Independent, host-only checks of native EQ serialization and restore order."""
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

HARNESS = r'''
#define _GNU_SOURCE
#define DMG_EQ_HOST_TEST
#include "eq_engine.h"
int __system_property_get(const char *name,char *out){(void)name;*out=0;return 0;}
#define CHECK(x) do{if(!(x)){fprintf(stderr,"independent state check failed line%d\n",__LINE__);return __LINE__;}}while(0)
static int exercise(u32 profile,const int gains[5]){
 struct eq_spec base={0},curve={1,{0}};memcpy(curve.gain,gains,5*sizeof(*gains));
 struct eq_state original,custom;struct eq_plan apply,restore;const struct dmg_eq_profile *p=&dmg_eq_profiles[profile];
 CHECK(build_state(profile,&base,&original));CHECK(build_state(profile,&curve,&custom));
 CHECK(get32(custom.param[0].data)==1 && custom.param[0].size==4);
 CHECK(value_equal(&original.param[2],&custom.param[2]));
 CHECK(parameter_shape(3,custom.param[3].data,custom.param[3].size));
 const unsigned char *cfg=custom.param[3].data;u32 stages=get16(cfg+14),n=p->expected_enabled?7:6;
 CHECK(get32(cfg)==(p->expected_enabled?2U:1U));CHECK(get32(cfg+4)==6 && !get32(cfg+8));CHECK(stages==n);
 u32 first=0;
 if(p->expected_enabled){
  CHECK(value_equal(&original.param[1],&custom.param[1]));
  CHECK(!memcmp(cfg+16,p->baseline[3]+16,20));
  CHECK(get16(cfg+16+20*n)==get16(p->baseline[3]+36));first=1;
  u32 remainder=4+12+22*n+2*(n&1);
  CHECK(custom.param[3].size==remainder+36);
  CHECK(get32(cfg+remainder)==0xfffffff8U && get32(cfg+remainder+4)==0xffff0007U);
  CHECK(!memcmp(cfg+remainder+8,p->baseline[3]+12,28));
 }else{
  CHECK(custom.param[3].size==4+12+22*n);
  CHECK(custom.param[1].size==16 && get32(custom.param[1].data)==1);
  CHECK(get32(custom.param[1].data+4)==6 && !get32(custom.param[1].data+8) && get32(custom.param[1].data+12)==1);
 }
 int sum=0;for(int i=0;i<5;i++)if(gains[i]>0)sum+=gains[i];
 CHECK((int)get32(cfg+16+20*first)==dmg_eq_headroom_q30[sum]);
 for(int k=1;k<5;k++)CHECK(!get32(cfg+16+20*first+4*k));
 CHECK(get16(cfg+16+20*n+2*first)==2);
 for(int i=0;i<5;i++){
  u32 at=first+1+i;for(int k=0;k<5;k++)CHECK((int)get32(cfg+16+20*at+4*k)==dmg_eq_coefficients[i][gains[i]+6].coeff[k]);
  CHECK(get16(cfg+16+20*n+2*at)==(u32)dmg_eq_coefficients[i][gains[i]+6].shift);
 }
 CHECK(make_plan(&original,&custom,0,&apply));CHECK(make_plan(&custom,&original,1,&restore));
 CHECK(apply.count==(p->expected_enabled?1U:3U));CHECK(restore.count==apply.count);
 CHECK(apply.index[0]==3);
 if(!p->expected_enabled){
  CHECK(apply.index[1]==1 && apply.index[2]==0);CHECK(!get32(apply.state[1].param[0].data) && !get32(apply.state[2].param[0].data));
  CHECK(restore.index[0]==0 && restore.index[1]==3 && restore.index[2]==1);
  for(u32 i=1;i<=restore.count;i++)CHECK(!get32(restore.state[i].param[0].data));
 }
 CHECK(state_equal(&apply.state[apply.count],&custom));CHECK(state_equal(&restore.state[restore.count],&original));
 for(u32 phase=0;phase<=apply.count;phase++){
  struct eq_plan partial;CHECK(make_plan(&apply.state[phase],&original,1,&partial));CHECK(state_equal(&partial.state[partial.count],&original));
  if(!p->expected_enabled && get32(apply.state[phase].param[0].data))CHECK(partial.index[0]==0);
 }
 custom.param[2].data[12]^=1;CHECK(!make_plan(&original,&custom,0,&apply));
 return 0;
}
static int lifecycle(void){
 struct eq_snapshot snapshot;struct eq_record record;memset(&snapshot,0,sizeof(snapshot));memset(&record,0,sizeof(record));
 snapshot.id.pid=1222;snapshot.id.ticks=1005;strcpy(snapshot.id.boot,"ba443430-ac58-4239-896e-e239e738a00c");
 record.used=1;record.id=snapshot.id;record.route.session_id=125;record.route.session=0x21000;record.route.graph=0x22000;
 snapshot.presence_count=1;snapshot.presence[0]=(struct eq_presence){125,3,1,0,0x21000,0x22000};
 CHECK(record_alive(&record,&snapshot));
 for(u32 state=0;state<=4;state++){snapshot.presence[0].state=state;CHECK(record_alive(&record,&snapshot));} /* Nonnull same graph retained, even transitional CLOSED. */
 snapshot.presence[0].state=0;snapshot.presence[0].graph=0;CHECK(!record_alive(&record,&snapshot));
 snapshot.presence[0].state=4;snapshot.presence[0].graph=0x22000;CHECK(record_alive(&record,&snapshot)); /* Paused retains state. */
 snapshot.presence[0].graph=0x23000;CHECK(!record_alive(&record,&snapshot)); /* Stable replacement graph. */
 snapshot.presence[0].graph=0x22000;snapshot.presence[0].session=0x24000;CHECK(!record_alive(&record,&snapshot)); /* Reused ID alone is not ownership. */
 snapshot.presence[0].session=0x21000;snapshot.presence_count=0;CHECK(!record_alive(&record,&snapshot));
 snapshot.presence_count=1;snapshot.id.ticks++;CHECK(!record_alive(&record,&snapshot));snapshot.id=record.id;
 snapshot.id.pid++;CHECK(!record_alive(&record,&snapshot));snapshot.id=record.id;
 snapshot.id.boot[0]='a';CHECK(!record_alive(&record,&snapshot));snapshot.id=record.id;
 memset(&eq_journal,0,sizeof(eq_journal));eq_journal.record[0]=record;
 struct eq_route replacement=record.route;replacement.aif=0x99999;replacement.profile=2;
 struct eq_record *created=new_record(&snapshot.id,&replacement);CHECK(created==&eq_journal.record[1]);CHECK(!memcmp(&eq_journal.record[0],&record,sizeof(record)));
 u32 remaining=999;CHECK(journal_lifecycle(&snapshot,0,&remaining) && remaining==2);
 snapshot.presence[0].state=0;snapshot.presence[0].graph=0;CHECK(journal_lifecycle(&snapshot,0,&remaining) && !remaining);
 return 0;
}
int main(void){
 int lifecycle_rc=lifecycle();if(lifecycle_rc)return lifecycle_rc;
 const int cases[][5]={{6,6,6,6,6},{-6,-6,-6,-6,-6},{6,-6,3,-2,1},{0,0,0,0,1}};
 for(u32 profile=0;profile<DMG_EQ_PROFILE_COUNT;profile++){
  for(u32 j=0;j<sizeof(cases)/sizeof(cases[0]);j++){int rc=exercise(profile,cases[j]);if(rc)return rc;}
  for(int band=0;band<5;band++)for(int gain=-6;gain<=6;gain++)if(gain){int values[5]={0};values[band]=gain;int rc=exercise(profile,values);if(rc)return rc;}
  struct eq_spec s={1,{0}};struct eq_state state;CHECK(!build_state(profile,&s,&state));s.gain[0]=7;CHECK(!build_state(profile,&s,&state));s.gain[0]=-7;CHECK(!build_state(profile,&s,&state));
  s.kind=2;s.gain[0]=0;CHECK(build_state(profile,&s,&state)==(profile==DMG_EQ_LEGACY_PILOT_PROFILE));
 }
 puts("INDEPENDENT_STATE_CHECKS_PASSED");return 0;
}
'''


class EqStateReviewTests(unittest.TestCase):
    def test_serialization_and_all_intermediate_restore_states(self):
        with tempfile.TemporaryDirectory(prefix="eq-state-review-") as tmp:
            cfile, executable = Path(tmp) / "check.c", Path(tmp) / "check"
            cfile.write_text(HARNESS)
            result = subprocess.run(
                ["gcc", "-std=c11", "-O1", "-g", "-fsanitize=address,undefined",
                 "-fno-omit-frame-pointer", "-Wno-unused-function", "-I", str(ROOT / "tools/native"),
                 str(cfile), "-ldl", "-o", str(executable)], capture_output=True, text=True,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            result = subprocess.run([str(executable)], capture_output=True, text=True, timeout=20)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertEqual(result.stderr, "")
            self.assertTrue(result.stdout.endswith("INDEPENDENT_STATE_CHECKS_PASSED\n"))


if __name__ == "__main__":
    unittest.main()
