"""Pocket ACE Speaker EQ: device isolation, the wire format of each stage and restore.

Host-only mocked transport and journal; never touches ADB.
"""
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from test_system_eq_native import HARNESS as TRANSACTIONS
from test_system_eq_dmg_native import DEVICE_MOCKS

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
import eq_generate_ace_fixtures as ace  # noqa: E402

MAIN = r'''
static int keys_for(const struct dmg_eq_graph_pattern *p,struct eq_keys *keys){memset(keys,0,sizeof(*keys));keys->n=p->keycount;for(u32 k=0;k<keys->n;k++){keys->key[k]=p->key[k];keys->value[k]=p->value[k];}return 1;}
int main(void){
 CHECK(EQ_FITELITE_PROFILE_BASE==14 && EQ_ACE_PROFILE_BASE==18 && EQ_ACE_PRIMARY_PROFILE==18 && EQ_ACE_ULL1_PROFILE==19 && EQ_ACE_ULL2_PROFILE==20 && EQ_S2PRO_PROFILE_BASE==24 && EQ_PROFILE_COUNT==28);
 test_hashes[0]="211cf2758d648ad2477c3bddc805f89a7e31db9c4c691a60d2cac0bb3bb8d1cb";
 test_hashes[1]="e66438ef0743582700cf82a6d9feea9b69f715655c672a5b54f069ea89080374";
 test_hashes[2]="04ff78634b6c8b20a1284265638d046a03935fb7e63fa882370634f7ce686611";
 test_hashes[3]="00fd59b33a3027e6be2752df3cab4acea3d3df112e5e0dfed4e618cacdf88cba";
 test_model="Pocket ACE";test_type="AR06";test_build="01.00_20250728_private_user";
 u32 files=0;
 for(u32 i=0;i<EQ_FACTORY_DSP_HASH_COUNT;i++){
  const struct eq_factory_dsp_hash *e=&eq_factory_dsp_hashes[i];test_hashes[4]=e->sha256;eq_device=EQ_DEVICE_UNSELECTED;
  if(strcmp(e->profile,"ace0728")){CHECK(!support_guard());continue;}
  files++;CHECK(support_guard() && eq_device==EQ_DEVICE_ACE0728 && eq_factory_flags==(e->mask&24u));
  CHECK(!strcmp(eq_device_name(),"ace0728"));
  for(u32 p=0;p<EQ_PROFILE_COUNT;p++)CHECK(eq_profile_allowed(p)==(p>=EQ_ACE_PROFILE_BASE && p<EQ_S2PRO_PROFILE_BASE));
  /* Same image, other firmware, model or type: refused. */
  test_build="01.00_20250708_private_user";eq_device=EQ_DEVICE_UNSELECTED;CHECK(!support_guard());
  test_build="01.00_20260303_private_user";eq_device=EQ_DEVICE_UNSELECTED;CHECK(!support_guard());test_build="01.00_20250728_private_user";
  test_model="Pocket EVO";test_type="AR07";eq_device=EQ_DEVICE_UNSELECTED;CHECK(!support_guard());
  test_model="Pocket DMG";test_type="AR02";eq_device=EQ_DEVICE_UNSELECTED;CHECK(!support_guard());
  test_model="Pocket ACE";test_type="AR07";eq_device=EQ_DEVICE_UNSELECTED;CHECK(!support_guard());test_type="AR06";
 }
 CHECK(files==64); /* 32, and the same 32 with mask bit 32 (0.8.1) */
 /* No other device's firmware accepts an ACE calibration, whatever the model says. */
 for(u32 j=0;j<EQ_FACTORY_DSP_HASH_COUNT;j++)if(!strcmp(eq_factory_dsp_hashes[j].profile,"ace0728")){test_hashes[4]=eq_factory_dsp_hashes[j].sha256;break;}
 test_model="Pocket EVO";test_type="AR07";test_build="01.00_20250708_private_user";eq_device=EQ_DEVICE_UNSELECTED;CHECK(!support_guard());
 test_model="Pocket ACE";test_type="AR06";test_build="01.00_20250728_private_user";
 for(int i=0;i<4;i++){const char *saved=test_hashes[i];test_hashes[i]="0000000000000000000000000000000000000000000000000000000000000000";
  eq_device=EQ_DEVICE_UNSELECTED;CHECK(!support_guard());test_hashes[i]=saved;}
 /* Graphs: the EVO's nine speaker graphs, mapped to IDs 18..23 in the EVO's order. */
 eq_device=EQ_DEVICE_ACE0728;struct eq_keys keys;
 for(u32 i=0;i<ACE0728_EQ_GRAPH_PATTERN_COUNT;i++){keys_for(&ace0728_eq_graph_patterns[i],&keys);CHECK(route_profile(&keys)==(int)(EQ_ACE_PROFILE_BASE+ace0728_eq_graph_patterns[i].profile));keys.value[0]^=0x100;CHECK(route_profile(&keys)<0);}
 CHECK(ACE0728_EQ_GRAPH_PATTERN_COUNT==DMG_EQ_GRAPH_PATTERN_COUNT);
 for(u32 i=0;i<DMG_EQ_GRAPH_PATTERN_COUNT;i++){const struct dmg_eq_graph_pattern *p=&dmg_eq_graph_patterns[i];keys_for(p,&keys);
  CHECK(route_profile(&keys)==(int)(EQ_ACE_PROFILE_BASE+p->profile));CHECK(!strcmp(eq_profile(EQ_ACE_PROFILE_BASE+p->profile)->name,eq_profile(p->profile)->name));}
 CHECK(!eq_profile_is_ull(18) && eq_profile_is_ull(19) && eq_profile_is_ull(20) && !eq_profile_is_ull(21) && !eq_profile_is_ull(22) && !eq_profile_is_ull(23));
 CHECK(eq_profile_group(18)==EQ_GROUP_PRIMARY && eq_profile_group(19)==EQ_GROUP_ULL && eq_profile_group(20)==EQ_GROUP_ULL);
 CHECK(eq_profile_group(21)==EQ_GROUP_MEDIA && eq_profile_group(22)==EQ_GROUP_MEDIA && eq_profile_group(23)==EQ_GROUP_MEDIA && eq_profile_group(24)==EQ_GROUP_ULL && eq_profile_group(28)==EQ_GROUP_COUNT);
 CHECK(eq_profile(18)->miid==0x40e6 && eq_profile(18)->sg==0xb0000025 && !eq_profile(18)->expected_enabled);
 CHECK(eq_profile(19)->miid==0x4310 && eq_profile(20)->miid==0x4311 && eq_profile(19)->expected_enabled==1 && eq_profile(20)->expected_enabled==1);
 CHECK(eq_profile(21)->miid==0x40e5 && eq_profile(22)->miid==0x42fc && eq_profile(23)->miid==0x4308 && eq_profile(24)->miid==0x433c && !eq_profile(28));
 /* The modules the helper only reads. */
 static const u32 expanders[6]={0x40cc,0x4312,0x4313,0x4017,0x42f8,0x4304},gains[6]={0,0,0,0x42e6,0x4300,0x430c};
 for(u32 p=0;p<6;p++){u32 expander,gain;eq_factory_modules(EQ_ACE_PROFILE_BASE+p,&expander,&gain);CHECK(expander==expanders[p] && gain==gains[p]);}
 /* EVO IDs are refused on the ACE, and ACE IDs on the EVO. */
 reset(3);CHECK(!run(0,&(struct eq_spec){0}) && !gets && !sets);
 eq_device=EQ_DEVICE_EVO0708;reset(21);CHECK(!run(0,&(struct eq_spec){0}) && !gets && !sets);CHECK(!new_record(&snap.id,&snap.routes[0]));
 eq_device=EQ_DEVICE_ACE0728;
 struct eq_spec flat={0},cut={4,{0},1,-1},bass={4,{12,12,0,0,0,0,0,0,0,0},0,0},ten={4,{12,11,3,-1,-12,0,2,0,-2,1},0,0};
 for(u32 flags=0;flags<=24;flags+=8){
  eq_factory_flags=flags;
  /* Primary: off with unity pregain. Switched on with our stages only, no compensation. */
  reset(18);struct eq_state baseline=actual;
  CHECK(get32(baseline.param[0].data)==0 && baseline.param[1].size==16 && !get32(baseline.param[1].data+12) && baseline.param[3].size==40);
  CHECK(baseline.param[2].size==16 && get32(baseline.param[2].data+12)==134217728U);
  CHECK(run(0,&flat) && !sets && !saves);
  CHECK(run(1,&cut) && prewrite_blocked);
  CHECK(sets==3 && set_indices[0]==3 && set_indices[1]==1 && set_indices[2]==0);
  CHECK(get32(actual.param[0].data)==1);
  const unsigned char *en=actual.param[1].data;CHECK(actual.param[1].size==16 && get32(en)==1 && get32(en+4)==6 && !get32(en+8) && get32(en+12)==1);
  CHECK(value_equal(&actual.param[2],&baseline.param[2]));
  const unsigned char *cfg=actual.param[3].data;CHECK(config_shape(cfg,actual.param[3].size));
  CHECK(actual.param[3].size==260 && get32(cfg)==1 && get32(cfg+4)==6 && !get32(cfg+8) && get16(cfg+14)==11);
  CHECK(get32(cfg+16)==(u32)dmg_eq_v2_manual_headroom_q30[1]);
  struct eq_record *r=find_record(&snap.id,&snap.routes[0]);CHECK(r && r->reserved==flags && !r->pending && !r->blocked);
  sets=0;CHECK(run(1,&bass) && sets==1 && set_indices[0]==3);
  CHECK(get32(actual.param[3].data+16)==(u32)dmg_eq_v2_auto_headroom_q30[24]);
  sets=0;CHECK(run(2,&flat) && sets==3 && set_indices[0]==0 && set_indices[1]==3 && set_indices[2]==1);
  CHECK(state_equal(&actual,&baseline) && !find_record(&snap.id,&snap.routes[0]));
  reset(18);actual.param[2].data[12]^=1;CHECK(!run(1,&cut) && !sets);
  /* Media: off with a dormant 0.501 pregain. Switched on with compensation; the dormant
   * factory stages are not part of what is written. Shared and offload already have L+R
   * enabled in their channel records, so that parameter is not written there. */
  for(u32 profile=21;profile<=23;profile++){
   reset(profile);baseline=actual;u32 writes=profile==23?3:2;
   CHECK(get32(baseline.param[0].data)==0 && baseline.param[1].size==(profile==23?28:16) && baseline.param[3].size==(profile==23?116:60));
   CHECK(baseline.param[2].size==16 && get32(baseline.param[2].data+12)==67243082U);
   CHECK(run(0,&flat) && !sets && !saves);
   CHECK(run(1,&cut) && prewrite_blocked && sets==writes && set_indices[0]==3 && set_indices[writes-1]==0);
   if(writes==3)CHECK(set_indices[1]==1);
   CHECK(get32(actual.param[0].data)==1);
   en=actual.param[1].data;CHECK(actual.param[1].size==16 && get32(en)==1 && get32(en+4)==6 && !get32(en+8) && get32(en+12)==1);
   CHECK(value_equal(&actual.param[2],&baseline.param[2]));
   cfg=actual.param[3].data;CHECK(config_shape(cfg,actual.param[3].size));
   CHECK(actual.param[3].size==260 && get32(cfg)==1 && get32(cfg+4)==6 && !get32(cfg+8) && get16(cfg+14)==11);
   CHECK(get32(cfg+16)==(u32)(((u64)(u32)dmg_eq_v2_manual_headroom_q30[1]*2143197244U)>>30));
   r=find_record(&snap.id,&snap.routes[0]);CHECK(r && r->reserved==flags && !r->pending && !r->blocked);
   sets=0;CHECK(run(1,&bass) && sets==1 && set_indices[0]==3);
   CHECK(get32(actual.param[3].data+16)==(u32)(((u64)(u32)dmg_eq_v2_auto_headroom_q30[24]*2143197244U)>>30));
   /* Restore: global off first, then the stock filter, then the stock channel records. */
   sets=0;CHECK(run(2,&flat) && sets==writes && set_indices[0]==0 && set_indices[1]==3);
   CHECK(state_equal(&actual,&baseline) && !find_record(&snap.id,&snap.routes[0]));
   /* A failed SET stays owned; OFF restores the stock bytes. */
   reset(profile);fault=1;CHECK(!run(1,&ten) && sets==1 && find_record(&snap.id,&snap.routes[0])->blocked);
   fault=0;CHECK(!run(1,&cut) && sets==1);CHECK(run(2,&flat) && state_equal(&actual,&baseline));
   /* An unexpected live pregain or filter is unknown: nothing is written. */
   reset(profile);actual.param[2].data[12]^=1;CHECK(!run(1,&cut) && !sets);
   reset(profile);actual.param[3].data[20]^=1;CHECK(!run(1,&cut) && !sets);
  }
  /* ULL keeps the ACE's own factory shelf: first for the speakers (unless the bass flag
   * bypasses it there), and always for the other channels. */
  for(u32 profile=19;profile<=20;profile++){reset(profile);baseline=actual;
   CHECK(get32(baseline.param[0].data)==1 && get32(baseline.param[2].data+12)==134217728U);
   const unsigned char *shelf=ace0728_eq_profiles[profile-18].baseline[3]+16;
   CHECK(memcmp(shelf,dmg_eq_profiles[1].baseline[3]+16,20));
   if(flags&8){CHECK(baseline.param[3].size==76 && !memcmp(baseline.param[3].data,eq_factory_ace_ull_bypass_config,76) && memcmp(baseline.param[3].data,eq_factory_ull_bypass_config,76));}
   else CHECK(baseline.param[3].size==40 && !memcmp(baseline.param[3].data+16,shelf,20));
   CHECK(run(0,&flat) && !sets && !saves);
   CHECK(run(1,&ten) && sets==1 && set_indices[0]==3);
   cfg=actual.param[3].data;u32 size=actual.param[3].size;CHECK(config_shape(cfg,size) && size==(flags&8?296:316) && get32(cfg)==2);
   CHECK(get32(cfg+4)==6 && !get32(cfg+8) && get16(cfg+14)==(flags&8?11:12));
   if(!(flags&8))CHECK(!memcmp(cfg+16,shelf,20));
   CHECK(get32(cfg+size-36)==0xfffffff8 && get32(cfg+size-32)==0xffff0007 && get16(cfg+size-26)==1 && !memcmp(cfg+size-24,shelf,20));
   for(u32 k=0;k<3;k++)CHECK(value_equal(&actual.param[k],&baseline.param[k]));
   sets=0;CHECK(run(2,&flat) && sets==1 && state_equal(&actual,&baseline) && !find_record(&snap.id,&snap.routes[0]));
   reset(profile);actual.param[3].data[20]^=1;CHECK(!run(1,&ten) && !sets);}
 }
 puts("ACE_NATIVE_CHECKS_PASSED");return 0;
}
'''


class AceNativeTests(unittest.TestCase):
    def run_harness(self, source):
        with tempfile.TemporaryDirectory(prefix='ace-eq-') as directory:
            folder = Path(directory); c = folder / 'test.c'; binary = folder / 'test'; c.write_text(source)
            subprocess.run(['gcc', '-std=c11', '-O1', '-g', '-fsanitize=address,undefined',
                            '-fno-omit-frame-pointer', '-Wno-unused-function', '-I', str(ROOT / 'tools/native'),
                            str(c), '-ldl', '-o', str(binary)], check=True)
            result = subprocess.run([str(binary)], capture_output=True, text=True, timeout=30)
            self.assertEqual(result.returncode, 0, result.stderr + result.stdout[-4000:])
            return result.stdout

    def test_guard_graphs_stage_writes_and_restore(self):
        prefix = TRANSACTIONS.split('int main(void){', 1)[0]
        prefix = prefix.replace('#include "EQ_NATIVE_SOURCE"', DEVICE_MOCKS + '\n#include "EQ_NATIVE_SOURCE"')
        prefix = prefix.replace('dmg_eq_profiles[snap.routes[0].profile].miid', 'eq_profile(snap.routes[0].profile)->miid')
        text = self.run_harness((prefix + MAIN).replace('EQ_NATIVE_SOURCE', str(ROOT / 'tools/native/system_eq.c')))
        self.assertIn('ACE_NATIVE_CHECKS_PASSED', text)

    def test_generated_tables_are_current(self):
        text, proof = ace.render_header()
        self.assertEqual((ROOT / 'tools/native/eq_ace_profiles.h').read_text(), text)
        self.assertEqual(proof['expected_global_profile_indexes'], [18, 19, 20, 21, 22, 23])
        self.assertEqual(len(proof['accepted_calibrations']), 64)  # 32, and the same 32 with mask bit 32 (0.8.1)
        self.assertEqual(json_text(proof), (ROOT / 'diagnostics/system-eq-investigation/eq-ace-fixture-proof.json').read_text())
        self.assertIn('{"primary",0xb0000025,0x40e6,0,', text)
        self.assertIn('{"ull1",0xb000004c,0x4310,1,', text)
        self.assertIn('{"ull2",0xb000004d,0x4311,1,', text)

    def test_app_backend_offers_the_eq_on_the_ace_only_by_its_own_profile(self):
        source = (ROOT / 'app/src/main/assets/payload/system_eq.sh').read_text()
        body = source.split('eq_supported() {', 1)[1].split('\n}', 1)[0]
        self.assertIn('ace0728) return 0;;', body)
        native = (ROOT / 'tools/native/system_eq.c').read_text()
        self.assertIn('property_is("ro.product.model","Pocket ACE") && property_is("ro.product.device.type","AR06") && fwace?EQ_DEVICE_ACE0728', native)
        self.assertEqual(native.count('EQ_DEVICE_ACE0728'), 1)
        self.assertEqual(native.count('fwace'), 3)


def json_text(proof):
    import json
    return json.dumps(proof, indent=2) + '\n'


if __name__ == '__main__':
    unittest.main()
