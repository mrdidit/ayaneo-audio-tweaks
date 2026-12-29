"""DMG device isolation, native stereo wire format and transaction faults."""
from fractions import Fraction
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from test_system_eq_native import HARNESS as TRANSACTIONS
from test_system_eq_journal import HARNESS as JOURNALS
from test_eq_discovery_review import HARNESS as DISCOVERY

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tools'))
import eq_generate_fixtures as fixtures

DEVICE_MOCKS = r'''
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
static const char *test_model="Pocket DMG", *test_type="AR02", *test_build="01.00_20250708_private_user";
static const char *test_hashes[5];
static unsigned int test_getuid(void){return 0;}
int __system_property_get(const char *name,char *out){
 const char *v=!strcmp(name,"ro.product.model")?test_model:!strcmp(name,"ro.product.device.type")?test_type:!strcmp(name,"ro.build.display.id")?test_build:"";
 strcpy(out,v);return (int)strlen(v);
}
static FILE *test_popen(const char *command,const char *mode){
 (void)mode;int i=strstr(command,"libagmclient.so")?0:strstr(command,"libagm.so")?1:strstr(command,"libar-gsl.so")?2:strstr(command,"AGMIPC")?3:4;
 FILE *file=tmpfile();if(!file)return 0;fprintf(file,"%s  file\n",test_hashes[i]);rewind(file);return file;
}
#define getuid test_getuid
#define popen test_popen
#define pclose fclose
/* Since 2026-12-29 the Speaker EQ helper fingerprints its guarded files in its own process
 * (tests/test_system_eq_guard.py runs that code on real files). In these tests the fingerprint of
 * a path still comes from the table above, through the same stand-in as before; every file has
 * the identity test_file_identity. */
static unsigned long long test_file_identity=1;static int test_fingerprints,test_identities;
#define EQ_GUARD_FINGERPRINT(path,out,id) (test_fingerprints++,memset((id),0,sizeof(*(id))),(id)->v[0]=test_file_identity,file_hash((path),(out)))
#define EQ_GUARD_IDENTITY(path,id) (test_identities++,memset((id),0,sizeof(*(id))),(id)->v[0]=test_file_identity,1)
'''

DMG_MAIN = r'''
int main(void){
 CHECK(EQ_DMG_PROFILE_BASE==6 && EQ_SMINI_PROFILE_BASE==10 && EQ_FITELITE_PROFILE_BASE==14 && EQ_ACE_PROFILE_BASE==18 && EQ_S2PRO_PROFILE_BASE==24 && EQ_PROFILE_COUNT==32);
 CHECK(sizeof(struct eq_journal)==118288 && sizeof(struct eq_journal_v1)==114704);
 test_hashes[0]="211cf2758d648ad2477c3bddc805f89a7e31db9c4c691a60d2cac0bb3bb8d1cb";
 test_hashes[1]="e66438ef0743582700cf82a6d9feea9b69f715655c672a5b54f069ea89080374";
 test_hashes[2]="04ff78634b6c8b20a1284265638d046a03935fb7e63fa882370634f7ce686611";
 test_hashes[3]="00fd59b33a3027e6be2752df3cab4acea3d3df112e5e0dfed4e618cacdf88cba";
 eq_device=EQ_DEVICE_UNSELECTED;
 for(u32 i=0;i<DMG0708_EQ_ACDB_HASH_COUNT;i++){test_hashes[4]=dmg0708_eq_supported_acdb_sha256[i];CHECK(support_guard() && eq_device==EQ_DEVICE_DMG0708);}
 test_hashes[4]=dmg_eq_supported_acdb_sha256[0];CHECK(!support_guard());test_hashes[4]=dmg0708_eq_supported_acdb_sha256[0];
 for(int i=0;i<4;i++){const char *saved=test_hashes[i];test_hashes[i]=test_hashes[4];CHECK(!support_guard());test_hashes[i]=saved;}
 /* Firmware 0303 is the same Pocket DMG with the same libraries: it is its own
  * device kind, accepted with its own calibration files only. */
 test_build="01.00_20260303_private_user";CHECK(!support_guard());
 eq_device=EQ_DEVICE_UNSELECTED;CHECK(!support_guard() && eq_device==EQ_DEVICE_DMG0303);
 {u32 files=0;for(u32 i=0;i<EQ_FACTORY_DSP_HASH_COUNT;i++){const struct eq_factory_dsp_hash *e=&eq_factory_dsp_hashes[i];if(strcmp(e->profile,"0303"))continue;files++;
   test_hashes[4]=e->sha256;eq_device=EQ_DEVICE_UNSELECTED;CHECK(support_guard() && eq_device==EQ_DEVICE_DMG0303 && eq_factory_flags==(e->mask&24u));
   CHECK(!strcmp(eq_device_name(),"dmg0303"));for(u32 p=0;p<EQ_PROFILE_COUNT;p++)CHECK(eq_profile_allowed(p)==(p>=EQ_DMG_PROFILE_BASE && p<EQ_SMINI_PROFILE_BASE));
   test_build="01.00_20250708_private_user";eq_device=EQ_DEVICE_UNSELECTED;CHECK(!support_guard());test_build="01.00_20260303_private_user";
  }CHECK(files==64);} /* 32, and the same 32 with mask bit 32 (0.8.1) */
 for(int i=0;i<4;i++){const char *saved=test_hashes[i];test_hashes[i]=test_hashes[4];eq_device=EQ_DEVICE_UNSELECTED;CHECK(!support_guard());test_hashes[i]=saved;}
 for(u32 i=0;i<DMG0708_EQ_GRAPH_PATTERN_COUNT;i++){
  const struct dmg_eq_graph_pattern *p=&dmg0708_eq_graph_patterns[i];struct eq_keys keys={0};keys.n=p->keycount;
  for(u32 k=0;k<keys.n;k++){keys.key[k]=p->key[k];keys.value[k]=p->value[k];}
  eq_device=EQ_DEVICE_DMG0303;CHECK(route_profile(&keys)==(int)(EQ_DMG_PROFILE_BASE+p->profile));
 }
 /* The EVO has no 0303 firmware. */
 test_model="Pocket EVO";test_type="AR07";test_hashes[4]=dmg_eq_supported_acdb_sha256[0];eq_device=EQ_DEVICE_UNSELECTED;CHECK(!support_guard() && eq_device==EQ_DEVICE_UNSELECTED);
 test_model="Pocket DMG";test_type="AR02";test_build="01.00_20250708_private_user";test_hashes[4]=dmg0708_eq_supported_acdb_sha256[0];eq_device=EQ_DEVICE_UNSELECTED;CHECK(support_guard() && eq_device==EQ_DEVICE_DMG0708);
 test_model="Pocket EVO";test_type="AR07";test_hashes[4]=dmg_eq_supported_acdb_sha256[0];CHECK(!support_guard());
 eq_device=EQ_DEVICE_UNSELECTED;CHECK(support_guard() && eq_device==EQ_DEVICE_EVO0708);test_type="AR02";CHECK(!support_guard());
 eq_device=EQ_DEVICE_UNSELECTED;CHECK(!select_eq_device(EQ_DEVICE_UNSELECTED));
 CHECK(select_eq_device(EQ_DEVICE_DMG0708) && !select_eq_device(EQ_DEVICE_EVO0708));
 /* Same graph keys select the current device's immutable profile ID. */
 for(u32 i=0;i<DMG0708_EQ_GRAPH_PATTERN_COUNT;i++){
  const struct dmg_eq_graph_pattern *p=&dmg0708_eq_graph_patterns[i];struct eq_keys keys={0};keys.n=p->keycount;
  for(u32 k=0;k<keys.n;k++){keys.key[k]=p->key[k];keys.value[k]=p->value[k];}
  CHECK(route_profile(&keys)==(int)(EQ_DMG_PROFILE_BASE+p->profile));keys.value[0]^=0x100;CHECK(route_profile(&keys)==-1);
 }
 CHECK(eq_profile_is_ull(7) && eq_profile_is_ull(8) && !eq_profile_is_ull(6) && !eq_profile_is_ull(9));
 struct eq_spec flat={0},ten={4,{12,11,3,-1,-12,0,2,0,-2,1},0,0},manual=ten,pilot={2,{0}};
 manual.headroom_mode=1;manual.preamp_half_db=0;
 struct eq_state expected,baseline;
 for(u32 profile=6;profile<10;profile++){
  reset(profile);baseline=actual;CHECK(run(0,&flat) && !sets && !saves);
  CHECK(!build_state(profile,&pilot,&expected));
  CHECK(run(1,&ten) && prewrite_blocked);CHECK(build_state(profile,&ten,&expected) && state_equal(&actual,&expected));
  CHECK(value_equal(&actual.param[2],&baseline.param[2]));
  const unsigned char *cfg=actual.param[3].data;CHECK(config_shape(cfg,actual.param[3].size));
  if(profile==6){
   CHECK(sets==3 && set_indices[0]==3 && set_indices[1]==1 && set_indices[2]==0);
   CHECK(actual.param[3].size==260 && get32(cfg)==1 && get16(cfg+14)==11);
   CHECK(get32(cfg+16)==(u32)(((u64)(u32)dmg_eq_v2_auto_headroom_q30[29]*2143197244U)>>30));
  }else{
   CHECK(sets==1 && set_indices[0]==3 && value_equal(&actual.param[1],&baseline.param[1]));
   if(profile==9){
    CHECK(actual.param[3].size==536 && get32(cfg)==2 && get32(cfg+4)==2 && get16(cfg+14)==11);
    CHECK(get32(cfg+16)==(u32)dmg_eq_v2_auto_headroom_q30[29]);
    CHECK(get32(cfg+260)==4 && !get32(cfg+264) && get16(cfg+270)==12);
    CHECK(!memcmp(cfg+272,baseline.param[3].data+28,20));
    CHECK(get16(cfg+512)==get16(baseline.param[3].data+48));
    CHECK(get32(cfg+292)==(u32)dmg_eq_v2_auto_headroom_q30[29]);
    /* Every user section is bit-identical between L and R after the stock R stage. */
    CHECK(!memcmp(cfg+16,cfg+292,220));CHECK(!memcmp(cfg+236,cfg+514,22));
   }else CHECK(actual.param[3].size==316 && get16(cfg+14)==12);
  }
  int before=sets;CHECK(run(1,&ten) && sets==before);CHECK(run(1,&manual) && sets==before+1);
  if(profile==6)CHECK(get32(actual.param[3].data+16)==2143197244U);
  CHECK(value_equal(&actual.param[2],&baseline.param[2]));
  struct eq_spec cut={4,{0},1,-1};CHECK(run(1,&cut));
  if(profile==6)CHECK(get32(actual.param[3].data+16)==(u32)(((u64)(u32)dmg_eq_v2_manual_headroom_q30[1]*2143197244U)>>30));
  sets=0;CHECK(run(2,&flat) && state_equal(&actual,&baseline) && !find_record(&snap.id,&snap.routes[0]));
  CHECK(sets==(profile==6?3:1));
  reset(profile);fault=1;CHECK(!run(1,&ten) && sets==1);CHECK(find_record(&snap.id,&snap.routes[0])->blocked);
  fault=0;CHECK(!run(1,&manual) && sets==1);CHECK(run(2,&flat) && state_equal(&actual,&baseline));
  reset(profile);fault=5;CHECK(!run(1,&ten) && sets==1);fault=0;actual.param[2].data[12]^=1;CHECK(!run(2,&flat) && sets==1);
  reset(profile);journal_ok=0;CHECK(!run(1,&ten) && !sets);
 }
 /* Direct engine calls cannot use another device's route, even identical ULL bytes. */
 reset(1);CHECK(!run(0,&flat) && !gets && !sets);CHECK(!new_record(&snap.id,&snap.routes[0]));
 reset(7);eq_device=EQ_DEVICE_EVO0708;CHECK(!run(0,&flat) && !gets && !sets);CHECK(!new_record(&snap.id,&snap.routes[0]));
 puts("ALL_DMG_NATIVE_CHECKS_PASSED");return 0;
}
'''

JOURNAL_EXTRA = r'''
 /* Valid CRC and gain specs cannot import a different device's profile IDs. */
 bad=good;bad.record[0]=imported.record[0];bad.record[0].route.profile=7;bad.crc=0;bad.crc=crc32(&bad,sizeof(bad));
 eq_directory=fd;CHECK(raw_save(&bad,0));eq_directory=-1;
 CHECK(!journal_open(0));finish();eq_device=EQ_DEVICE_DMG0708;
 CHECK(journal_open(0) && eq_journal.record[0].route.profile==7);finish();eq_device=EQ_DEVICE_DMG0303;
 CHECK(journal_open(0) && eq_journal.record[0].route.profile==7);finish();
 legacy_fixture(&old);eq_directory=fd;CHECK(raw_save_bytes(&old,sizeof(old),0));eq_directory=-1;
 CHECK(!journal_open(0));finish();eq_device=EQ_DEVICE_EVO0708;
'''


class DmgNativeTests(unittest.TestCase):
    def run_harness(self,source,runtime=False):
        with tempfile.TemporaryDirectory(prefix='dmg-eq-port-') as directory:
            folder=Path(directory);c=folder/'test.c';binary=folder/'test';c.write_text(source)
            subprocess.run(['gcc','-std=c11','-O1','-g','-fsanitize=address,undefined',
                            '-fno-omit-frame-pointer','-Wno-unused-function','-I',str(ROOT/'tools/native'),
                            str(c),'-ldl','-o',str(binary)],check=True)
            args=[str(binary)]
            if runtime:
                path=folder/'runtime';path.mkdir(mode=0o700);args.append(str(path))
            result=subprocess.run(args,capture_output=True,text=True,timeout=30)
            self.assertEqual(result.returncode,0,result.stderr+result.stdout[-4000:])
            return result.stdout

    def test_device_guard_stereo_wire_format_and_fault_recovery(self):
        prefix=TRANSACTIONS.split('int main(void){',1)[0]
        prefix=prefix.replace('#include "EQ_NATIVE_SOURCE"',DEVICE_MOCKS+'\n#include "EQ_NATIVE_SOURCE"')
        prefix=prefix.replace('dmg_eq_profiles[snap.routes[0].profile].miid','eq_profile(snap.routes[0].profile)->miid')
        text=self.run_harness((prefix+DMG_MAIN).replace('EQ_NATIVE_SOURCE',str(ROOT/'tools/native/system_eq.c')))
        self.assertIn('ALL_DMG_NATIVE_CHECKS_PASSED',text)

    def test_journal_device_membership_preserves_released_abi(self):
        text=JOURNALS.replace(' CHECK(!unlinkat(fd,"journal.bin",0));CHECK(!fchmod(fd,0777));',JOURNAL_EXTRA+'\n CHECK(!unlinkat(fd,"journal.bin",0));CHECK(!fchmod(fd,0777));')
        text=text.replace('EQ_ENGINE_SOURCE',str(ROOT/'tools/native/eq_engine.h'))
        self.assertIn('ALL_JOURNAL_FILE_CHECKS_PASSED',self.run_harness(text,runtime=True))

    def test_appended_ull_ids_obey_same_bounded_discovery_rules(self):
        for profile,device in ((7,'DMG0708'),(8,'DMG0708'),(7,'DMG0303')):
            text=DISCOVERY.replace('int main(void){','int main(void){\n eq_device=EQ_DEVICE_'+device+';')
            text=text.replace('?1:-1;',f'?{profile}:-1;')
            text=text.replace('good.routes[0].profile==1',f'good.routes[0].profile=={profile}')
            self.assertIn('INDEPENDENT_DISCOVERY_CHECKS_PASSED',self.run_harness(text))

    def test_0303_unit_reports_what_the_helper_pins(self):
        # Read from a Pocket DMG with firmware 0303; the record says what was and was not established.
        record=json.loads((ROOT/'diagnostics/firmware/20260303/eq-transport-identity.json').read_text())
        source=(ROOT/'tools/native/system_eq.c').read_text()
        self.assertEqual(record['firmware'],'01.00_20260303_private_user')
        self.assertEqual((record['model'],record['device_type']),('Pocket DMG','AR02'))
        self.assertIn('"ro.build.display.id","'+record['firmware']+'"',source)
        pinned=record['libraries_pinned_by_the_helper']
        self.assertEqual(len(pinned),4)
        for path,digest in pinned.items():
            self.assertIn('"'+path+'"',source)
            self.assertIn('"'+digest+'"',source)
        # The helper computes these fingerprints itself (2026-12-29); it starts no program for them.
        self.assertNotIn('sha256sum',source)
        self.assertNotIn('popen',source)
        accepted=(ROOT/'tools/native/eq_factory_dsp_profiles.h').read_text()
        self.assertIn('{"0303", "%s", 7u}'%record['mounted_calibration']['sha256'],accepted)
        output=record['helper']['output']
        self.assertEqual((output['eq_supported'],output['eq_device_profile'],output['success']),('1','dmg0303','1'))
        self.assertIn('any EQ write on 0303',record['not_established'])

    def test_primary_compensation_has_no_gain_overshoot(self):
        pregain=67243082;compensation=2143197244
        self.assertEqual(compensation,(1<<57)//pregain)
        self.assertLess(compensation,1<<31)
        net=Fraction(pregain*compensation,1<<57)
        self.assertLessEqual(net,1)
        self.assertGreater(net,Fraction(999999999,1000000000))
        # Independently check every actual Auto/Manual lookup, including unity.
        _,auto,manual,_=fixtures.coefficient_tables_v2()
        for scalar in auto+manual:
            combined=scalar*compensation//(1<<30)
            self.assertGreater(combined,0)
            self.assertLess(combined,1<<31)
            self.assertLessEqual(Fraction(combined*pregain,1<<57),Fraction(scalar,1<<30))


if __name__=='__main__':unittest.main()
