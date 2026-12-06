"""Host-only faults for the native transaction/journal state machine. No ADB."""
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
static struct eq_state actual;
static struct eq_snapshot snap;
static int sets,gets,saves,fault,fail_set_number,guard_ok,journal_ok;
static u32 set_indices[16];
static int prewrite_blocked;
int eq_test_guard(const struct eq_identity *id,const struct eq_route *r,int cache){(void)id;(void)r;return cache && guard_ok;}
int eq_test_journal_save(void){saves++;return journal_ok;}
static int get_mock(u32 sid,void *data,size_t total){
 gets++;struct eq_apm *h=data;u32 index=4;for(u32 i=0;i<4;i++)if(h->pid==dmg_eq_pids[i])index=i;
 if(sid!=snap.routes[0].session_id || index==4 || h->miid!=dmg_eq_profiles[snap.routes[0].profile].miid || h->error!=0xa5a5a5a5 || h->size!=dmg_eq_get_capacities[index] || total!=16+((h->size+7)&~7U))return -90;
 if(fault==2 && sets)return -2;
 h->size=actual.param[index].size;h->error=0;memcpy((unsigned char *)data+16,actual.param[index].data,h->size);
 if(fault==5 && sets && index==2)((unsigned char *)data)[28]^=1;
 return 0;
}
static int set_mock(u32 sid,void *data,size_t total){
 struct eq_apm *h=data;u32 index=4;for(u32 i=0;i<4;i++)if(h->pid==dmg_eq_pids[i])index=i;
 if(sid!=snap.routes[0].session_id || index==4 || index==2 || h->miid!=dmg_eq_profiles[snap.routes[0].profile].miid || h->error || total!=16+((h->size+7)&~7U) || !saves)return -91;
 struct eq_record *r=find_record(&snap.id,&snap.routes[0]);if(!r || !r->pending || !r->blocked)prewrite_blocked=0;
 set_indices[sets++]=index;value_set(&actual.param[index],(unsigned char *)data+16,h->size);
 if(fault==3)((unsigned char *)data)[-1]=0;
 if(fault==4)((unsigned char *)data)[total]=0;
 return fault==1 && sets==fail_set_number?-1:0;
}
static void reset(u32 profile){
 memset(&eq_journal,0,sizeof(eq_journal));memset(&snap,0,sizeof(snap));snap.id.pid=44;snap.id.ticks=700;strcpy(snap.id.boot,"fixture-boot");snap.count=1;snap.presence_count=1;
 snap.routes[0].profile=profile;snap.routes[0].session_id=125;snap.routes[0].session=0x1000;snap.routes[0].graph=0x2000;snap.routes[0].handle=0x3000;
 snap.presence[0]=(struct eq_presence){125,3,1,0,0x1000,0x2000};
 struct eq_spec zero={0};build_state(profile,&zero,&actual);sets=gets=saves=fault=0;fail_set_number=1;guard_ok=journal_ok=prewrite_blocked=1;eq_io_fatal=0;active_count=changed_count=unknown_count=modified_count=pilot_active=failed_count=paths_mask=restore_pending_count=0;
}
static int run(int mode,const struct eq_spec *desired){return run_route(&snap,&snap.routes[0],get_mock,set_mock,mode,desired);}
#define CHECK(x) do{if(!(x)){fprintf(stderr,"FAILED line %d: %s\n",__LINE__,#x);return __LINE__;}}while(0)
int main(void){
 struct eq_spec flat={0},curve={1,{6,2,-2,1,-4}},other={1,{-2,0,2,3,0}},legacy={2,{0}};struct eq_state expected,baseline;
 for(u32 profile=0;profile<6;profile++){
  reset(profile);baseline=actual;CHECK(run(0,&flat) && !sets && !saves);
  CHECK(run(1,&curve) && prewrite_blocked);CHECK(build_state(profile,&curve,&expected) && state_equal(&actual,&expected));
  if(dmg_eq_profiles[profile].expected_enabled)CHECK(sets==1 && set_indices[0]==3);else CHECK(sets==3 && set_indices[0]==3 && set_indices[1]==1 && set_indices[2]==0);
  int before_sets=sets,before_saves=saves;CHECK(run(1,&curve) && sets==before_sets && saves==before_saves);
  CHECK(run(1,&other) && sets==before_sets+1 && set_indices[sets-1]==3);
  sets=0;CHECK(run(2,&flat) && state_equal(&actual,&baseline));if(dmg_eq_profiles[profile].expected_enabled)CHECK(sets==1 && set_indices[0]==3);else CHECK(sets==3 && set_indices[0]==0 && set_indices[1]==3 && set_indices[2]==1);
  CHECK(!find_record(&snap.id,&snap.routes[0]));
 }
 reset(1);CHECK(build_state(1,&legacy,&actual));CHECK(run(0,&flat) && pilot_active==1 && !sets && !saves);CHECK(run(2,&flat) && sets==1 && actual.param[3].size==40);
 reset(1);build_state(1,&legacy,&actual);CHECK(run(1,&curve) && sets==1 && prewrite_blocked);
 reset(0);actual.param[2].data[12]^=1;CHECK(!run(1,&curve) && !sets && unknown_count==1);
 reset(0);guard_ok=0;CHECK(!run(1,&curve) && !sets);
 reset(0);journal_ok=0;CHECK(!run(1,&curve) && !sets);
 reset(0);fault=1;CHECK(!run(1,&curve) && sets==1);struct eq_record *r=find_record(&snap.id,&snap.routes[0]);CHECK(r && r->pending && r->blocked);fault=0;CHECK(!run(1,&curve) && sets==1);CHECK(run(2,&flat) && sets==2 && !find_record(&snap.id,&snap.routes[0]));
 reset(0);fault=2;CHECK(!run(1,&curve) && sets==1);fault=0;CHECK(!run(1,&curve) && sets==1);CHECK(run(2,&flat) && sets==2);
 for(int canary=3;canary<=4;canary++){reset(0);fault=canary;CHECK(!run(1,&curve) && sets==1 && eq_io_fatal);CHECK(find_record(&snap.id,&snap.routes[0])->blocked);int before=gets;fault=0;eq_io_fatal=0;CHECK(!run(1,&curve) && sets==1);CHECK(gets==before+4);CHECK(run(2,&flat));}
 reset(0);CHECK(run(1,&curve));sets=0;fault=1;fail_set_number=1;CHECK(!run(2,&flat) && sets==1 && get32(actual.param[0].data)==0);fault=0;CHECK(run(2,&flat) && !find_record(&snap.id,&snap.routes[0]));
 /* Crash after a write-ahead checkpoint can never authorize automatic retry. */
 reset(0);r=new_record(&snap.id,&snap.routes[0]);r->source=flat;r->target=curve;r->pending=r->blocked=1;CHECK(!run(1,&curve) && sets==0);CHECK(run(2,&flat) && sets==0 && !r->used);
 /* A failed readback with an unrelated parameter change blocks restoration. */
 reset(0);fault=5;CHECK(!run(1,&curve) && sets==1);fault=0;actual.param[2].data[12]^=1;CHECK(!run(2,&flat) && sets==1);
 /* Volume changes keep ownership, but graph handles and AIF identity do not. */
 reset(1);CHECK(run(1,&curve));struct eq_route altered=snap.routes[0];altered.sckv.n=1;altered.sckv.key[0]=0xa4000000;altered.sckv.value[0]=4;CHECK(same_incarnation(&snap.id,&altered,&snap.id,&snap.routes[0]));altered.handle++;CHECK(!same_incarnation(&snap.id,&altered,&snap.id,&snap.routes[0]));
 /* Lifecycle preserves stopped graphs, retires proven closed/replaced ones. */
 u32 remaining;snap.presence[0].state=4;CHECK(journal_lifecycle(&snap,0,&remaining) && remaining==1);snap.presence[0].state=0;snap.presence[0].graph=0;CHECK(journal_lifecycle(&snap,1,&remaining) && remaining==0);
 reset(1);CHECK(run(1,&curve));snap.presence[0].graph=0x9999;CHECK(journal_lifecycle(&snap,1,&remaining) && remaining==0);
 reset(1);CHECK(run(1,&curve));snap.routes[0].aif=123;CHECK(journal_lifecycle(&snap,0,&remaining) && remaining==1);
 /* The HAL reconnects a running stream to the speaker when another stream changes the
  * speaker's sample format: only the device's media format differs and the filters are
  * back at the factory state. The record follows the stream and the curve is written again. */
 struct eq_spec none={0};struct eq_route earlier;u32 used=0;
 reset(1);snap.routes[0].device_media[0]=48000;snap.routes[0].device_media[1]=2;snap.routes[0].device_media[2]=2;snap.routes[0].device_media[3]=1;CHECK(run(1,&curve));
 earlier=snap.routes[0];snap.routes[0].device_media[2]=3;build_state(1,&none,&actual);
 CHECK(same_stream_reconnected(&snap.id,&earlier,&snap.id,&snap.routes[0]) && !same_stream_reconnected(&snap.id,&earlier,&snap.id,&earlier));
 CHECK(!find_record(&snap.id,&snap.routes[0]) && find_record(&snap.id,&earlier));
 journal_follow_reconnects(&snap);CHECK(find_record(&snap.id,&snap.routes[0]) && !find_record(&snap.id,&earlier));
 sets=0;CHECK(run(1,&curve) && sets && build_state(1,&curve,&expected) && state_equal(&actual,&expected));
 for(u32 i=0;i<EQ_JOURNAL_RECORDS;i++)used+=eq_journal.record[i].used;CHECK(used==1);
 CHECK(journal_lifecycle(&snap,0,&remaining) && remaining==1);
 CHECK(run(2,&flat) && build_state(1,&none,&expected) && state_equal(&actual,&expected) && !find_record(&snap.id,&snap.routes[0]));
 /* Filters that kept the curve are recognised without a write, and a check of a reset stream drops the record. */
 reset(1);CHECK(run(1,&curve));snap.routes[0].device_media[2]=3;journal_follow_reconnects(&snap);sets=0;CHECK(run(1,&curve) && !sets);
 reset(1);CHECK(run(1,&curve));snap.routes[0].device_media[2]=3;build_state(1,&none,&actual);journal_follow_reconnects(&snap);CHECK(run(0,&flat) && !find_record(&snap.id,&snap.routes[0]));
 /* Without following, the stream would get a second record and the first would stay behind. */
 reset(1);CHECK(run(1,&curve));earlier=snap.routes[0];snap.routes[0].device_media[2]=3;build_state(1,&none,&actual);CHECK(run(1,&curve) && find_record(&snap.id,&earlier) && find_record(&snap.id,&snap.routes[0]));
 /* Another graph handle is not a reconnect, and a route that has its own record is never taken. */
 reset(1);CHECK(run(1,&curve));snap.routes[0].device_media[2]=3;snap.routes[0].handle++;journal_follow_reconnects(&snap);CHECK(!find_record(&snap.id,&snap.routes[0]));
 reset(1);CHECK(run(1,&curve));earlier=snap.routes[0];snap.routes[0].device_media[2]=3;r=new_record(&snap.id,&snap.routes[0]);CHECK(r);r->source=r->target=curve;journal_follow_reconnects(&snap);CHECK(find_record(&snap.id,&earlier) && find_record(&snap.id,&snap.routes[0])==r);
 /* Same-session metadata/profile changes cannot overwrite paused ownership. */
 reset(1);for(u32 i=0;i<EQ_JOURNAL_RECORDS;i++){struct eq_route route=snap.routes[0];route.session_id=100+i;route.graph=1000+i;CHECK(new_record(&snap.id,&route));}struct eq_route next=snap.routes[0];next.session_id=100;next.profile=0;next.graph=9999;CHECK(!new_record(&snap.id,&next));
 /* Committed ownership may recognize an active same-MIID alias, never pending. */
 reset(1);CHECK(run(1,&curve));struct eq_route alias=snap.routes[0];alias.session_id=126;alias.session=0x4000;alias.graph=0x5000;snap.routes[1]=alias;snap.count=2;struct eq_spec recognized;CHECK(alias_state(&snap,&alias,&actual,&recognized) && spec_equal(&recognized,&curve));r=&eq_journal.record[0];r->pending=1;CHECK(!alias_state(&snap,&alias,&actual,&recognized));r->pending=0;r->blocked=1;CHECK(!alias_state(&snap,&alias,&actual,&recognized));
 /* Ten half-dB bands retain factory bytes, channel masks and pregain. */
 struct eq_spec ten={4,{12,11,3,-1,-12,0,2,0,-2,1},0,0},manual=ten,attenuation={4,{0},1,-48};manual.headroom_mode=1;manual.preamp_half_db=-7;
 for(u32 profile=0;profile<6;profile++){
  reset(profile);baseline=actual;CHECK(run(1,&ten) && prewrite_blocked);CHECK(build_state(profile,&ten,&expected) && state_equal(&actual,&expected));
  const unsigned char *cfg=actual.param[3].data;int factory=dmg_eq_profiles[profile].expected_enabled;u32 stages=11+factory;
  CHECK(actual.param[3].size==(factory?316:260));CHECK(get32(cfg)==(factory?2U:1U));CHECK(get32(cfg+4)==6 && !get32(cfg+8) && get16(cfg+14)==stages);
  CHECK(value_equal(&actual.param[2],&baseline.param[2]));
  CHECK(get32(cfg+16+20*factory)==(u32)dmg_eq_v2_auto_headroom_q30[29]);
  if(factory){CHECK(!memcmp(cfg+16,baseline.param[3].data+16,20));CHECK(get16(cfg+16+20*stages)==get16(baseline.param[3].data+36));u32 other_offset=4+12+22*stages+2*(stages&1);CHECK(get32(cfg+other_offset)==0xfffffff8U && get32(cfg+other_offset+4)==0xffff0007U && get16(cfg+other_offset+10)==1);CHECK(!memcmp(cfg+other_offset+12,baseline.param[3].data+16,20));}
  CHECK(run(1,&manual));CHECK(get32(actual.param[3].data+16+20*factory)==(u32)dmg_eq_v2_manual_headroom_q30[7]);
  struct eq_spec changed=manual;changed.gain[1]=-12;CHECK(run(1,&changed));CHECK(get32(actual.param[3].data+16+20*factory)==(u32)dmg_eq_v2_manual_headroom_q30[7]);
  CHECK(run(1,&attenuation));CHECK(get32(actual.param[3].data+16+20*factory)==(u32)dmg_eq_v2_manual_headroom_q30[48]);
  sets=0;CHECK(run(2,&flat) && state_equal(&actual,&baseline) && !find_record(&snap.id,&snap.routes[0]));
 }
 /* Switching layouts is explicit; both generations remain recoverable. */
 reset(1);CHECK(run(1,&curve));CHECK(run(0,&flat) && find_record(&snap.id,&snap.routes[0])->target.kind==1);CHECK(run(1,&ten));CHECK(run(1,&curve));CHECK(run(2,&flat));
 reset(0);fault=1;CHECK(!run(1,&curve));fault=0;int written=sets;CHECK(!run(1,&ten) && sets==written);CHECK(run(2,&flat));CHECK(run(1,&ten));
 reset(0);fault=1;CHECK(!run(1,&ten));fault=0;written=sets;CHECK(!run(1,&ten) && sets==written);CHECK(run(2,&flat));
 reset(1);CHECK(run(1,&ten));alias=snap.routes[0];alias.session_id=126;alias.session=0x4000;alias.graph=0x5000;snap.routes[1]=alias;snap.count=2;CHECK(alias_state(&snap,&alias,&actual,&recognized) && spec_equal(&recognized,&ten));
 /* Spec/CLI boundaries are validated before any device discovery or GET. */
 struct eq_spec invalid=ten;invalid.gain[9]=13;CHECK(!spec_valid(&invalid));invalid=ten;invalid.preamp_half_db=-49;CHECK(!spec_valid(&invalid));invalid=ten;invalid.headroom_mode=2;CHECK(!spec_valid(&invalid));invalid=curve;invalid.gain[5]=1;CHECK(!spec_valid(&invalid));invalid=curve;invalid.preamp_half_db=-1;CHECK(!spec_valid(&invalid));
 char *args[]={"eq","--apply-v2","manual","-48","-12","-11","-1","0","1","2","3","4","11","12"};int mode;struct eq_spec parsed;
 CHECK(parse_arguments(14,args,&mode,&parsed) && mode==1 && parsed.kind==4 && parsed.headroom_mode==1 && parsed.preamp_half_db==-48 && parsed.gain[0]==-12 && parsed.gain[9]==12);
 const char *bad_values[]={"-49","1","-0","00","-01","1.5","+1","999999999999999999","","-"};for(u32 i=0;i<sizeof(bad_values)/sizeof(bad_values[0]);i++){args[3]=(char *)bad_values[i];CHECK(!parse_arguments(14,args,&mode,&parsed));}args[3]="0";
 CHECK(!parse_arguments(13,args,&mode,&parsed));args[2]="unknown";CHECK(!parse_arguments(14,args,&mode,&parsed));args[2]="manual";
 for(u32 i=4;i<14;i++)args[i]="0";CHECK(parse_arguments(14,args,&mode,&parsed) && parsed.kind==0 && spec_valid(&parsed));args[3]="-1";CHECK(parse_arguments(14,args,&mode,&parsed) && parsed.kind==4 && spec_valid(&parsed));args[2]="auto";CHECK(parse_arguments(14,args,&mode,&parsed) && parsed.kind==0 && spec_valid(&parsed));
 for(u32 i=4;i<14;i++){args[i]="13";CHECK(!parse_arguments(14,args,&mode,&parsed));args[i]="-13";CHECK(!parse_arguments(14,args,&mode,&parsed));args[i]="0";}
 char *old_args[]={"eq","--apply","4","4","-2","-2","-2"};CHECK(parse_arguments(7,old_args,&mode,&parsed) && parsed.kind==1 && parsed.gain[0]==4 && parsed.gain[4]==-2 && !parsed.gain[5] && !parsed.headroom_mode && !parsed.preamp_half_db);
 puts("ALL_NATIVE_TRANSACTION_CHECKS_PASSED");return 0;
}
'''


class NativeTransactions(unittest.TestCase):
    def test_transaction_faults_and_lifecycle(self):
        with tempfile.TemporaryDirectory(prefix='dmg-eq-native-') as directory:
            directory = Path(directory)
            source, binary = directory/'check.c', directory/'check'
            source.write_text(HARNESS.replace('EQ_NATIVE_SOURCE', str(ROOT/'tools/native/system_eq.c')))
            subprocess.run(['gcc', '-std=c11', '-O1', '-g', '-fsanitize=address,undefined',
                            '-fno-omit-frame-pointer', '-Wno-unused-function', str(source), '-ldl', '-o', str(binary)], check=True)
            result = subprocess.run([str(binary)], capture_output=True, text=True, timeout=30)
            self.assertEqual(result.returncode, 0, result.stderr + result.stdout[-3000:])
            self.assertTrue(result.stdout.endswith('ALL_NATIVE_TRANSACTION_CHECKS_PASSED\n'))


if __name__ == '__main__':
    unittest.main()
