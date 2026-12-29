"""Pocket DS Speaker EQ: device isolation, Media and Primary stage wire format and restore.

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
import eq_generate_ds_fixtures as ds  # noqa: E402

MAIN = r'''
static int keys_for(const struct dmg_eq_graph_pattern *p,struct eq_keys *keys){memset(keys,0,sizeof(*keys));keys->n=p->keycount;for(u32 k=0;k<keys->n;k++){keys->key[k]=p->key[k];keys->value[k]=p->value[k];}return 1;}
int main(void){
 CHECK(EQ_S2PRO_PROFILE_BASE==24 && EQ_DS_PROFILE_BASE==28 && EQ_DS_MEDIA_PROFILE==30 && EQ_DS_PRIMARY_PROFILE==31 && EQ_PROFILE_COUNT==32);
 test_hashes[0]="211cf2758d648ad2477c3bddc805f89a7e31db9c4c691a60d2cac0bb3bb8d1cb";
 test_hashes[1]="e66438ef0743582700cf82a6d9feea9b69f715655c672a5b54f069ea89080374";
 test_hashes[2]="04ff78634b6c8b20a1284265638d046a03935fb7e63fa882370634f7ce686611";
 test_hashes[3]="00fd59b33a3027e6be2752df3cab4acea3d3df112e5e0dfed4e618cacdf88cba";
 test_model="Pocket DS";test_type="AR11";test_build="01.00_20261226_private_user";
 u32 files=0;
 for(u32 i=0;i<EQ_FACTORY_DSP_HASH_COUNT;i++){
  const struct eq_factory_dsp_hash *e=&eq_factory_dsp_hashes[i];test_hashes[4]=e->sha256;eq_device=EQ_DEVICE_UNSELECTED;
  if(strcmp(e->profile,"ds1226")){CHECK(!support_guard());continue;}
  files++;CHECK(support_guard() && eq_device==EQ_DEVICE_DS1226 && eq_factory_flags==(e->mask&24u));
  CHECK(!strcmp(eq_device_name(),"ds1226"));
  for(u32 p=0;p<EQ_PROFILE_COUNT;p++)CHECK(eq_profile_allowed(p)==(p>=EQ_DS_PROFILE_BASE && p<EQ_PROFILE_COUNT));
  /* Same image, other firmware, model or type: refused. The earlier Pocket DS firmware too. */
  test_build="01.00_20260822_private_user";eq_device=EQ_DEVICE_UNSELECTED;CHECK(!support_guard());
  test_build="01.00_20260123_private_user";eq_device=EQ_DEVICE_UNSELECTED;CHECK(!support_guard());test_build="01.00_20261226_private_user";
  test_model="Pocket S mini";test_type="AR16";eq_device=EQ_DEVICE_UNSELECTED;CHECK(!support_guard());
  test_model="Pocket DMG";test_type="AR02";eq_device=EQ_DEVICE_UNSELECTED;CHECK(!support_guard());
  test_model="Pocket DS";test_type="AR16";eq_device=EQ_DEVICE_UNSELECTED;CHECK(!support_guard());
  test_type="";eq_device=EQ_DEVICE_UNSELECTED;CHECK(!support_guard());test_type="AR11";
 }
 CHECK(files==64); /* 32, and the same 32 with mask bit 32 */
 /* Every other device refuses every Pocket DS calibration file. */
 {static const char *others[][3]={{"Pocket DMG","AR02","01.00_20250708_private_user"},{"Pocket DMG","AR02","01.00_20260303_private_user"},{"Pocket EVO","AR07","01.00_20250708_private_user"},{"Pocket S mini","AR16","01.00_20260123_private_user"},{"Pocket ACE","AR06","01.00_20250728_private_user"}};
  for(u32 o=0;o<5;o++){test_model=others[o][0];test_type=others[o][1];test_build=others[o][2];
   for(u32 j=0;j<EQ_FACTORY_DSP_HASH_COUNT;j++)if(!strcmp(eq_factory_dsp_hashes[j].profile,"ds1226")){test_hashes[4]=eq_factory_dsp_hashes[j].sha256;eq_device=EQ_DEVICE_UNSELECTED;CHECK(!support_guard());}}
  test_model="Pocket DS";test_type="AR11";test_build="01.00_20261226_private_user";}
 test_hashes[4]=eq_factory_dsp_hashes[0].sha256;eq_device=EQ_DEVICE_UNSELECTED;CHECK(!support_guard());
 for(int i=0;i<4;i++){const char *saved=test_hashes[i];test_hashes[i]="0000000000000000000000000000000000000000000000000000000000000000";
  for(u32 j=0;j<EQ_FACTORY_DSP_HASH_COUNT;j++)if(!strcmp(eq_factory_dsp_hashes[j].profile,"ds1226")){test_hashes[4]=eq_factory_dsp_hashes[j].sha256;break;}
  eq_device=EQ_DEVICE_UNSELECTED;CHECK(!support_guard());test_hashes[i]=saved;}
 /* Graphs: ULL, Media and Primary map to IDs 28..31, the same keys as the S mini's. */
 eq_device=EQ_DEVICE_DS1226;struct eq_keys keys;
 CHECK(DS1226_EQ_GRAPH_PATTERN_COUNT==SMINI0123_EQ_GRAPH_PATTERN_COUNT);
 for(u32 i=0;i<DS1226_EQ_GRAPH_PATTERN_COUNT;i++){keys_for(&ds1226_eq_graph_patterns[i],&keys);CHECK(route_profile(&keys)==(int)(EQ_DS_PROFILE_BASE+ds1226_eq_graph_patterns[i].profile));keys.value[0]^=0x100;CHECK(route_profile(&keys)==-1);
  CHECK(!memcmp(&ds1226_eq_graph_patterns[i],&smini0123_eq_graph_patterns[i],sizeof(struct dmg_eq_graph_pattern)));}
 CHECK(eq_profile_is_ull(28) && eq_profile_is_ull(29) && !eq_profile_is_ull(30) && !eq_profile_is_ull(31));
 CHECK(eq_profile_group(28)==EQ_GROUP_ULL && eq_profile_group(29)==EQ_GROUP_ULL && eq_profile_group(30)==EQ_GROUP_MEDIA && eq_profile_group(31)==EQ_GROUP_PRIMARY && eq_profile_group(32)==EQ_GROUP_COUNT);
 CHECK(eq_profile(31)->miid==0x40e6 && eq_profile(31)->sg==0xb0000025 && eq_profile(31)->expected_enabled==0);
 CHECK(eq_profile(28)->miid==0x42f6 && eq_profile(29)->miid==0x42f9 && eq_profile(30)->miid==0x40e5 && eq_profile(30)->sg==0xb0000008 && !eq_profile(32));
 /* The modules the helper only reads are the S mini's instances. */
 {u32 e,g;eq_factory_modules(28,&e,&g);CHECK(e==0x42f7 && !g);eq_factory_modules(29,&e,&g);CHECK(e==0x42fa && !g);
  eq_factory_modules(30,&e,&g);CHECK(e==0x4017 && g==0x42e6);eq_factory_modules(31,&e,&g);CHECK(e==0x40cc && !g);}
 /* S mini and DMG IDs are refused on the Pocket DS, and Pocket DS IDs on the S mini and the DMG. */
 reset(13);CHECK(!run(0,&(struct eq_spec){0}) && !gets && !sets);
 reset(9);CHECK(!run(0,&(struct eq_spec){0}) && !gets && !sets);
 eq_device=EQ_DEVICE_SMINI0123;reset(30);CHECK(!run(0,&(struct eq_spec){0}) && !gets && !sets);CHECK(!new_record(&snap.id,&snap.routes[0]));
 eq_device=EQ_DEVICE_DMG0708;reset(31);CHECK(!run(0,&(struct eq_spec){0}) && !gets && !sets);CHECK(!new_record(&snap.id,&snap.routes[0]));
 eq_device=EQ_DEVICE_S2PRO1126;reset(28);CHECK(!run(0,&(struct eq_spec){0}) && !gets && !sets);
 eq_device=EQ_DEVICE_DS1226;
 struct eq_spec flat={0},cut={4,{0},1,-1},bass={4,{12,12,0,0,0,0,0,0,0,0},0,0},ten={4,{12,11,3,-1,-12,0,2,0,-2,1},0,0};
 for(u32 flags=0;flags<=24;flags+=8){
  eq_factory_flags=flags;
  /* Media and Primary: each stage is off at the factory with a dormant pregain, whatever the
   * flags; the first write switches it on with compensation. No flag changes either stage. */
  for(u32 profile=30;profile<=31;profile++){
   reset(profile);struct eq_state baseline=actual;
   CHECK(get32(baseline.param[0].data)==0 && baseline.param[1].size==28 && baseline.param[3].size==(profile==30?40:104));
   CHECK(get16(baseline.param[3].data+14)==(profile==30?1:4));
   CHECK(baseline.param[2].size==16 && get32(baseline.param[2].data+12)==67243082U);
   CHECK(run(0,&flat) && !sets && !saves);
   CHECK(run(1,&cut) && prewrite_blocked);
   CHECK(sets==3 && set_indices[0]==3 && set_indices[1]==1 && set_indices[2]==0);
   CHECK(get32(actual.param[0].data)==1);
   const unsigned char *en=actual.param[1].data;CHECK(actual.param[1].size==16 && get32(en)==1 && get32(en+4)==6 && !get32(en+8) && get32(en+12)==1);
   CHECK(value_equal(&actual.param[2],&baseline.param[2]));
   const unsigned char *cfg=actual.param[3].data;CHECK(config_shape(cfg,actual.param[3].size));
   /* Our eleven stages only: the factory's unity stages are not carried along. */
   CHECK(actual.param[3].size==260 && get32(cfg)==1 && get32(cfg+4)==6 && !get32(cfg+8) && get16(cfg+14)==11);
   CHECK(get32(cfg+16)==(u32)(((u64)(u32)dmg_eq_v2_manual_headroom_q30[1]*2143197244U)>>30));
   struct eq_record *r=find_record(&snap.id,&snap.routes[0]);CHECK(r && r->reserved==flags && !r->pending && !r->blocked);
   sets=0;CHECK(run(1,&bass) && sets==1 && set_indices[0]==3);
   CHECK(get32(actual.param[3].data+16)==(u32)(((u64)(u32)dmg_eq_v2_auto_headroom_q30[24]*2143197244U)>>30));
   /* Restore: global off first, then the stock filter, then the stock channel records. */
   sets=0;CHECK(run(2,&flat) && sets==3 && set_indices[0]==0 && set_indices[1]==3 && set_indices[2]==1);
   CHECK(state_equal(&actual,&baseline) && !find_record(&snap.id,&snap.routes[0]));
   /* A failed SET stays owned; OFF restores the stock bytes. */
   reset(profile);fault=1;CHECK(!run(1,&ten) && sets==1 && find_record(&snap.id,&snap.routes[0])->blocked);
   fault=0;CHECK(!run(1,&cut) && sets==1);CHECK(run(2,&flat) && state_equal(&actual,&baseline));
   /* An unexpected live pregain, filter or enable is unknown: nothing is written. */
   reset(profile);actual.param[2].data[12]^=1;CHECK(!run(1,&cut) && !sets);
   reset(profile);actual.param[3].data[20]^=1;CHECK(!run(1,&cut) && !sets);
   reset(profile);actual.param[0].data[0]^=1;CHECK(!run(1,&cut) && !sets);
  }
  /* ULL keeps its factory stage, as on the DMG and the S mini. */
  for(u32 profile=28;profile<=29;profile++){reset(profile);struct eq_state baseline=actual;CHECK(run(1,&ten) && sets==1 && set_indices[0]==3);
   CHECK(actual.param[3].size==(flags&8?296:316));CHECK(run(2,&flat) && state_equal(&actual,&baseline));}
 }
 puts("DS_NATIVE_CHECKS_PASSED");return 0;
}
'''


class DsNativeTests(unittest.TestCase):
    def run_harness(self, source):
        with tempfile.TemporaryDirectory(prefix='ds-eq-') as directory:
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
        self.assertIn('DS_NATIVE_CHECKS_PASSED', text)

    def test_generated_tables_are_current(self):
        text, proof = ds.render_header()
        self.assertEqual((ROOT / 'tools/native/eq_ds_profiles.h').read_text(), text)
        self.assertEqual(proof['expected_global_profile_indexes'], [28, 29, 30, 31])
        self.assertEqual(len(proof['accepted_calibrations']), 64)  # 32, and the same 32 with mask bit 32
        self.assertIn('{"primary",0xb0000025,0x40e6,0,', text)
        self.assertEqual((ROOT / 'diagnostics/system-eq-investigation/eq-ds-fixture-proof.json').read_text().count('"eq_parameters_as_expected": true'), 64)

    def test_ull_and_media_baselines_are_the_s_minis_and_primary_is_not(self):
        def rows(name, prefix):
            text = (ROOT / 'tools/native' / name).read_text()
            return {line.split('[]=')[0].replace(prefix, ''): line.split('[]=')[1]
                    for line in text.splitlines() if line.startswith('static const unsigned char ' + prefix)}
        mine, theirs = rows('eq_ds_profiles.h', 'ds1226'), rows('eq_smini_profiles.h', 'smini0123')
        self.assertEqual(set(mine), set(theirs))
        self.assertEqual(len(mine), 16)
        differing = sorted(key.rsplit('profile_', 1)[1] for key in mine if mine[key] != theirs[key])
        # Primary: off, two channel records and four unity stages here; on with a bass cut on the S mini.
        self.assertEqual(differing, ['3_param_0', '3_param_1', '3_param_3'])

    def test_app_backend_offers_the_eq_on_the_pocket_ds(self):
        source = (ROOT / 'app/src/main/assets/payload/system_eq.sh').read_text()
        body = source.split('eq_supported() {', 1)[1].split('\n}', 1)[0]
        self.assertIn('ds1226) return 0;;', body)
        self.assertIn('Pocket DS 1226', body)


if __name__ == '__main__':
    unittest.main()
