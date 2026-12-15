"""Pocket S mini Speaker EQ: device isolation, Media stage wire format and restore.

Host-only mocked transport and journal; never touches ADB.
"""
from fractions import Fraction
import math
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from test_system_eq_native import HARNESS as TRANSACTIONS
from test_system_eq_dmg_native import DEVICE_MOCKS

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
import eq_generate_fixtures as fixtures  # noqa: E402
import eq_generate_smini_fixtures as smini  # noqa: E402

MAIN = r'''
static int keys_for(const struct dmg_eq_graph_pattern *p,struct eq_keys *keys){memset(keys,0,sizeof(*keys));keys->n=p->keycount;for(u32 k=0;k<keys->n;k++){keys->key[k]=p->key[k];keys->value[k]=p->value[k];}return 1;}
int main(void){
 CHECK(EQ_SMINI_PROFILE_BASE==10 && EQ_SMINI_MEDIA_PROFILE==12 && EQ_SMINI_PRIMARY_PROFILE==13 && EQ_FITELITE_PROFILE_BASE==14 && EQ_ACE_PROFILE_BASE==18 && EQ_S2PRO_PROFILE_BASE==24 && EQ_PROFILE_COUNT==28);
 test_hashes[0]="211cf2758d648ad2477c3bddc805f89a7e31db9c4c691a60d2cac0bb3bb8d1cb";
 test_hashes[1]="e66438ef0743582700cf82a6d9feea9b69f715655c672a5b54f069ea89080374";
 test_hashes[2]="04ff78634b6c8b20a1284265638d046a03935fb7e63fa882370634f7ce686611";
 test_hashes[3]="00fd59b33a3027e6be2752df3cab4acea3d3df112e5e0dfed4e618cacdf88cba";
 test_model="Pocket S mini";test_type="AR16";test_build="01.00_20260123_private_user";
 u32 files=0;
 for(u32 i=0;i<EQ_FACTORY_DSP_HASH_COUNT;i++){
  const struct eq_factory_dsp_hash *e=&eq_factory_dsp_hashes[i];test_hashes[4]=e->sha256;eq_device=EQ_DEVICE_UNSELECTED;
  if(strcmp(e->profile,"smini0123")){CHECK(!support_guard());continue;}
  files++;CHECK(support_guard() && eq_device==EQ_DEVICE_SMINI0123 && eq_factory_flags==(e->mask&24u));
  CHECK(!strcmp(eq_device_name(),"smini0123"));
  for(u32 p=0;p<EQ_PROFILE_COUNT;p++)CHECK(eq_profile_allowed(p)==(p>=EQ_SMINI_PROFILE_BASE && p<EQ_FITELITE_PROFILE_BASE));
  /* Same image, other firmware, model or type: refused. */
  test_build="01.00_20260303_private_user";eq_device=EQ_DEVICE_UNSELECTED;CHECK(!support_guard());test_build="01.00_20260123_private_user";
  test_model="Pocket DMG";test_type="AR02";eq_device=EQ_DEVICE_UNSELECTED;CHECK(!support_guard());
  test_model="Pocket S mini";test_type="AR07";eq_device=EQ_DEVICE_UNSELECTED;CHECK(!support_guard());test_type="AR16";
 }
 CHECK(files==64); /* 32, and the same 32 with mask bit 32 (0.8.1) */
 test_hashes[4]=eq_factory_dsp_hashes[0].sha256;eq_device=EQ_DEVICE_UNSELECTED;CHECK(!support_guard());
 for(int i=0;i<4;i++){const char *saved=test_hashes[i];test_hashes[i]="0000000000000000000000000000000000000000000000000000000000000000";
  for(u32 j=0;j<EQ_FACTORY_DSP_HASH_COUNT;j++)if(!strcmp(eq_factory_dsp_hashes[j].profile,"smini0123")){test_hashes[4]=eq_factory_dsp_hashes[j].sha256;break;}
  eq_device=EQ_DEVICE_UNSELECTED;CHECK(!support_guard());test_hashes[i]=saved;}
 /* Graphs: ULL, Media and Primary map to IDs 10..13, the same keys as the DMG's. */
 eq_device=EQ_DEVICE_SMINI0123;struct eq_keys keys;
 for(u32 i=0;i<SMINI0123_EQ_GRAPH_PATTERN_COUNT;i++){keys_for(&smini0123_eq_graph_patterns[i],&keys);CHECK(route_profile(&keys)==(int)(EQ_SMINI_PROFILE_BASE+smini0123_eq_graph_patterns[i].profile));keys.value[0]^=0x100;CHECK(route_profile(&keys)==-1);}
 for(u32 i=0;i<DMG0708_EQ_GRAPH_PATTERN_COUNT;i++){const struct dmg_eq_graph_pattern *p=&dmg0708_eq_graph_patterns[i];keys_for(p,&keys);
  int r=route_profile(&keys);CHECK(r>=(int)EQ_SMINI_PROFILE_BASE && eq_profile_group((u32)r)==eq_profile_group(EQ_DMG_PROFILE_BASE+p->profile));}
 CHECK(eq_profile_is_ull(10) && eq_profile_is_ull(11) && !eq_profile_is_ull(12) && !eq_profile_is_ull(13));
 CHECK(eq_profile_group(10)==EQ_GROUP_ULL && eq_profile_group(11)==EQ_GROUP_ULL && eq_profile_group(12)==EQ_GROUP_MEDIA && eq_profile_group(13)==EQ_GROUP_PRIMARY);
 CHECK(eq_profile(13)->miid==0x40e6 && eq_profile(13)->sg==0xb0000025 && eq_profile(13)->expected_enabled==1);
 CHECK(eq_profile(11)->miid==0x42f9 && eq_profile(12)->miid==0x40e5 && eq_profile(12)->sg==0xb0000008);
 /* DMG IDs are refused on the S mini, and S mini IDs on the DMG. */
 reset(9);CHECK(!run(0,&(struct eq_spec){0}) && !gets && !sets);
 eq_device=EQ_DEVICE_DMG0708;reset(12);CHECK(!run(0,&(struct eq_spec){0}) && !gets && !sets);CHECK(!new_record(&snap.id,&snap.routes[0]));
 eq_device=EQ_DEVICE_SMINI0123;
 struct eq_spec flat={0},cut={4,{0},1,-1},bass={4,{12,12,0,0,0,0,0,0,0,0},0,0},ten={4,{12,11,3,-1,-12,0,2,0,-2,1},0,0};
 for(u32 flags=0;flags<=24;flags+=8){
  eq_factory_flags=flags;
  /* Media: the stage is off; the first write switches it on with compensation. */
  reset(12);struct eq_state baseline=actual;
  CHECK(get32(baseline.param[0].data)==0 && baseline.param[1].size==28 && baseline.param[3].size==40);
  CHECK(baseline.param[2].size==16 && get32(baseline.param[2].data+12)==67243082U);
  CHECK(run(0,&flat) && !sets && !saves);
  CHECK(run(1,&cut) && prewrite_blocked);
  CHECK(sets==3 && set_indices[0]==3 && set_indices[1]==1 && set_indices[2]==0);
  CHECK(get32(actual.param[0].data)==1);
  const unsigned char *en=actual.param[1].data;CHECK(actual.param[1].size==16 && get32(en)==1 && get32(en+4)==6 && !get32(en+8) && get32(en+12)==1);
  CHECK(value_equal(&actual.param[2],&baseline.param[2]));
  const unsigned char *cfg=actual.param[3].data;CHECK(config_shape(cfg,actual.param[3].size));
  CHECK(actual.param[3].size==260 && get32(cfg)==1 && get32(cfg+4)==6 && !get32(cfg+8) && get16(cfg+14)==11);
  CHECK(get32(cfg+16)==(u32)(((u64)(u32)dmg_eq_v2_manual_headroom_q30[1]*2143197244U)>>30));
  struct eq_record *r=find_record(&snap.id,&snap.routes[0]);CHECK(r && r->reserved==flags && !r->pending && !r->blocked);
  /* The bass test after it changes only the configuration. */
  sets=0;CHECK(run(1,&bass) && sets==1 && set_indices[0]==3);
  CHECK(get32(actual.param[3].data+16)==(u32)(((u64)(u32)dmg_eq_v2_auto_headroom_q30[24]*2143197244U)>>30));
  /* Restore: global off first, then the stock filter, then the stock channel records. */
  sets=0;CHECK(run(2,&flat) && sets==3 && set_indices[0]==0 && set_indices[1]==3 && set_indices[2]==1);
  CHECK(state_equal(&actual,&baseline) && !find_record(&snap.id,&snap.routes[0]));
  /* A failed SET stays owned; OFF restores the stock bytes. */
  reset(12);fault=1;CHECK(!run(1,&ten) && sets==1 && find_record(&snap.id,&snap.routes[0])->blocked);
  fault=0;CHECK(!run(1,&cut) && sets==1);CHECK(run(2,&flat) && state_equal(&actual,&baseline));
  /* An unexpected live pregain is unknown: nothing is written. */
  reset(12);actual.param[2].data[12]^=1;CHECK(!run(1,&cut) && !sets);
  /* Primary keeps the factory stages of the selected calibration (four, or the
   * one unity stage under the bass flag), then ours; its pregain is never written. */
  reset(13);baseline=actual;
  CHECK(get32(baseline.param[0].data)==1 && baseline.param[1].size==16);
  CHECK(get32(baseline.param[2].data+12)==(flags&16?134217728U:67243082U));
  u32 factory=flags&8?1:4;CHECK(baseline.param[3].size==(flags&8?40:104) && get16(baseline.param[3].data+14)==factory);
  CHECK(run(0,&flat) && !sets && !saves);
  CHECK(run(1,&ten) && sets==1 && set_indices[0]==3 && prewrite_blocked);
  cfg=actual.param[3].data;CHECK(config_shape(cfg,actual.param[3].size));
  u32 total=factory+11;CHECK(get32(cfg)==1 && get32(cfg+4)==6 && !get32(cfg+8) && get16(cfg+14)==total);
  CHECK(actual.param[3].size==16+22*total+2*(total&1));
  /* The factory stages first, unchanged; then our headroom stage with no compensation. */
  for(u32 i=0;i<factory;i++){CHECK(!memcmp(cfg+16+i*20,baseline.param[3].data+16+i*20,20));CHECK(get16(cfg+16+total*20+i*2)==get16(baseline.param[3].data+16+factory*20+i*2));}
  CHECK(get32(cfg+16+factory*20)==(u32)dmg_eq_v2_auto_headroom_q30[29]);
  for(u32 k=0;k<3;k++)CHECK(value_equal(&actual.param[k],&baseline.param[k]));
  sets=0;CHECK(run(2,&flat) && sets==1 && state_equal(&actual,&baseline) && !find_record(&snap.id,&snap.routes[0]));
  /* A live filter that is not the selected calibration's is unknown: nothing is written. */
  reset(13);actual.param[3].data[20]^=1;CHECK(!run(1,&ten) && !sets);
  reset(13);actual.param[2].data[12]^=1;CHECK(!run(1,&ten) && !sets);
  /* ULL keeps its factory stage, as on the DMG. */
  for(u32 profile=10;profile<=11;profile++){reset(profile);baseline=actual;CHECK(run(1,&ten) && sets==1 && set_indices[0]==3);
   CHECK(actual.param[3].size==(flags&8?296:316));CHECK(run(2,&flat) && state_equal(&actual,&baseline));}
 }
 puts("SMINI_NATIVE_CHECKS_PASSED");return 0;
}
'''


class SminiNativeTests(unittest.TestCase):
    def run_harness(self, source):
        with tempfile.TemporaryDirectory(prefix='smini-eq-') as directory:
            folder = Path(directory); c = folder / 'test.c'; binary = folder / 'test'; c.write_text(source)
            subprocess.run(['gcc', '-std=c11', '-O1', '-g', '-fsanitize=address,undefined',
                            '-fno-omit-frame-pointer', '-Wno-unused-function', '-I', str(ROOT / 'tools/native'),
                            str(c), '-ldl', '-o', str(binary)], check=True)
            result = subprocess.run([str(binary)], capture_output=True, text=True, timeout=30)
            self.assertEqual(result.returncode, 0, result.stderr + result.stdout[-4000:])
            return result.stdout

    def test_guard_graphs_media_write_and_restore(self):
        prefix = TRANSACTIONS.split('int main(void){', 1)[0]
        prefix = prefix.replace('#include "EQ_NATIVE_SOURCE"', DEVICE_MOCKS + '\n#include "EQ_NATIVE_SOURCE"')
        prefix = prefix.replace('dmg_eq_profiles[snap.routes[0].profile].miid', 'eq_profile(snap.routes[0].profile)->miid')
        text = self.run_harness((prefix + MAIN).replace('EQ_NATIVE_SOURCE', str(ROOT / 'tools/native/system_eq.c')))
        self.assertIn('SMINI_NATIVE_CHECKS_PASSED', text)

    def test_generated_tables_are_current(self):
        text, proof = smini.render_header()
        self.assertEqual((ROOT / 'tools/native/eq_smini_profiles.h').read_text(), text)
        self.assertEqual(proof['expected_global_profile_indexes'], [10, 11, 12, 13])
        self.assertEqual(len(proof['accepted_calibrations']), 64)  # 32, and the same 32 with mask bit 32 (0.8.1)
        self.assertIn('{"primary",0xb0000025,0x40e6,1,', text)

    def test_flat_half_db_test_is_half_a_db_and_never_louder(self):
        _, auto, manual, _ = fixtures.coefficient_tables_v2()
        pregain, compensation = 67243082, (1 << 57) // 67243082
        combined = manual[1] * compensation // (1 << 30)
        gain = Fraction(combined * pregain, 1 << 57)
        self.assertAlmostEqual(20 * math.log10(gain), -0.5, delta=0.01)
        for scalar in auto + manual:
            self.assertLessEqual(Fraction(scalar * compensation // (1 << 30) * pregain, 1 << 57), Fraction(scalar, 1 << 30))

    def test_app_backend_offers_the_eq_on_the_s_mini(self):
        source = (ROOT / 'app/src/main/assets/payload/system_eq.sh').read_text()
        body = source.split('eq_supported() {', 1)[1].split('\n}', 1)[0]
        self.assertIn('smini0123) return 0;;', body)
        self.assertIn('Pocket S mini 0123', body)

    def test_bench_build_cannot_replace_the_app_helper(self):
        source = (ROOT / 'tools/build_system_eq.py').read_text()
        self.assertIn("startswith('/data/local/tmp/')", source)
        self.assertIn('A bench build cannot replace the app helper', source)
        self.assertIn('#define EQ_JOURNAL_DIRECTORY "/data/adb/dmg_audio_fix/system-eq"',
                      (ROOT / 'tools/native/eq_engine.h').read_text())


if __name__ == '__main__':
    unittest.main()
