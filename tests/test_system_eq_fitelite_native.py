"""Pocket FIT Elite Speaker EQ: device isolation, the ULL stage, Media and Primary wire format and restore.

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
import eq_generate_fitelite_fixtures as fitgen  # noqa: E402

FIT_LIBRARIES = r'''
static const char *fit_hashes[5]={"a1b7e7e9045be9c3d9999c150997f3e695d221921b830f24ae7d003b830c0d37","33606803f91c30485919b2684cd593c60d2bbbb919480702db1f9be08fa7befa","4da4f07af25431624ab7a7fedf34a7158a969ce2714de6d5e38e958b742f9050","c9a82064597778882ae4af970be97e3d792cbdc16693234fd2326965bd749051","4ba5c9d0216f89de7e68f8b9e1625037b5ea172c96deda2ab36aae864350ff46"};
static const char *fit_acdb;static int fit_mode;static const char *fit_seen_acdb_path;
static FILE *fit_popen(const char *command,const char *mode){
 if(!fit_mode)return test_popen(command,mode);
 (void)mode;const char *v=strstr(command,"libagmclient.so")?fit_hashes[0]:strstr(command,"/libagm.so")?fit_hashes[1]:strstr(command,"libar-gsl.so")?fit_hashes[2]:strstr(command,"libagmipcservice.so")?fit_hashes[3]:strstr(command,"agm-V1-ndk.so")?fit_hashes[4]:strstr(command,"sun_qrd_sku2/QRD_sun_sku2_acdb_cal.acdb")?(fit_seen_acdb_path=command,fit_acdb):"0000000000000000000000000000000000000000000000000000000000000000";
 FILE *file=tmpfile();if(!file)return 0;fprintf(file,"%s  file\n",v);rewind(file);return file;
}
#undef popen
#define popen fit_popen
'''

MAIN = r'''
static int keys_for(const struct dmg_eq_graph_pattern *p,struct eq_keys *keys){memset(keys,0,sizeof(*keys));keys->n=p->keycount;for(u32 k=0;k<keys->n;k++){keys->key[k]=p->key[k];keys->value[k]=p->value[k];}return 1;}
int main(void){
 CHECK(EQ_FITELITE_PROFILE_BASE==14 && EQ_FITELITE_ULL1_PROFILE==14 && EQ_FITELITE_ULL2_PROFILE==15 && EQ_FITELITE_MEDIA_PROFILE==16 && EQ_FITELITE_PRIMARY_PROFILE==17 && EQ_ACE_PROFILE_BASE==18 && EQ_S2PRO_PROFILE_BASE==24 && EQ_PROFILE_COUNT==32);
 CHECK(sizeof(struct eq_journal)==118288 && sizeof(struct eq_journal_v1)==114704);
 /* Guard: only the FIT Elite firmware, model, empty device type, its five libraries and its calibrations. */
 fit_mode=1;test_model="Pocket FIT Elite";test_type="";test_build="01.00_20260409_private_user";u32 files=0;
 for(u32 i=0;i<EQ_FACTORY_DSP_HASH_COUNT;i++){
  const struct eq_factory_dsp_hash *e=&eq_factory_dsp_hashes[i];fit_acdb=e->sha256;eq_device=EQ_DEVICE_UNSELECTED;
  if(strcmp(e->profile,"fitelite0409")){CHECK(!support_guard());continue;}
  files++;CHECK(support_guard() && eq_device==EQ_DEVICE_FITELITE0409 && eq_factory_flags==(e->mask&24u));CHECK(!strcmp(eq_device_name(),"fitelite0409"));
  for(u32 p=0;p<EQ_PROFILE_COUNT;p++)CHECK(eq_profile_allowed(p)==(p>=EQ_FITELITE_PROFILE_BASE && p<EQ_ACE_PROFILE_BASE));
  test_build="01.00_20260123_private_user";eq_device=EQ_DEVICE_UNSELECTED;CHECK(!support_guard());test_build="01.00_20260409_private_user";
  test_model="Pocket S mini";eq_device=EQ_DEVICE_UNSELECTED;CHECK(!support_guard());test_model="Pocket FIT Elite";
  test_type="AR16";eq_device=EQ_DEVICE_UNSELECTED;CHECK(!support_guard());test_type="";
 }
 CHECK(files==32 && fit_seen_acdb_path);
 for(int i=0;i<5;i++){const char *saved=fit_hashes[i];fit_hashes[i]="0000000000000000000000000000000000000000000000000000000000000000";fit_acdb=eq_factory_dsp_hashes[0].sha256;
  for(u32 j=0;j<EQ_FACTORY_DSP_HASH_COUNT;j++)if(!strcmp(eq_factory_dsp_hashes[j].profile,"fitelite0409")){fit_acdb=eq_factory_dsp_hashes[j].sha256;break;}
  eq_device=EQ_DEVICE_UNSELECTED;CHECK(!support_guard());fit_hashes[i]=saved;}
 /* The kalama devices never reach the FIT branch, and the FIT never reaches theirs. */
 fit_mode=0;test_model="Pocket S mini";test_type="AR16";test_build="01.00_20260123_private_user";
 test_hashes[0]="211cf2758d648ad2477c3bddc805f89a7e31db9c4c691a60d2cac0bb3bb8d1cb";test_hashes[1]="e66438ef0743582700cf82a6d9feea9b69f715655c672a5b54f069ea89080374";
 test_hashes[2]="04ff78634b6c8b20a1284265638d046a03935fb7e63fa882370634f7ce686611";test_hashes[3]="00fd59b33a3027e6be2752df3cab4acea3d3df112e5e0dfed4e618cacdf88cba";
 for(u32 j=0;j<EQ_FACTORY_DSP_HASH_COUNT;j++)if(!strcmp(eq_factory_dsp_hashes[j].profile,"fitelite0409")){test_hashes[4]=eq_factory_dsp_hashes[j].sha256;eq_device=EQ_DEVICE_UNSELECTED;CHECK(!support_guard());}
 /* Discovery constants: the FIT HAL and speaker backend, kalama ones unchanged. */
 struct eq_keys dg={1,{0xa2000000},{0xa2000001}},dc0={0},dc1={1,{0xa9000000},{2}};
 eq_device=EQ_DEVICE_SMINI0123;CHECK(eq_session_pool_offset()==0x2ac88 && !strcmp(eq_hal_command(),"/vendor/bin/hw/android.hardware.audio.service_64") && !strcmp(eq_hal_pid_property(),"init.svc_debug_pid.vendor.audio-hal"));
 CHECK(eq_speaker_device("CODEC_DMA-LPAIF_WSA-RX-0",7,&dg,&dc1) && !eq_speaker_device("MI2S-LPAIF-RX-SECONDARY",16,&dg,&dc0));
 eq_device=EQ_DEVICE_FITELITE0409;CHECK(eq_session_pool_offset()==0x34368 && !strcmp(eq_hal_command(),"/vendor/bin/hw/audiohalservice.qti") && !strcmp(eq_hal_pid_property(),"init.svc_debug_pid.vendor.audio-hal-aidl") && !strcmp(eq_hal_state_property(),"init.svc.vendor.audio-hal-aidl"));
 CHECK(eq_speaker_device("MI2S-LPAIF-RX-SECONDARY",16,&dg,&dc0) && !eq_speaker_device("MI2S-LPAIF-RX-SECONDARY",7,&dg,&dc0) && !eq_speaker_device("MI2S-LPAIF-RX-SECONDARY",16,&dg,&dc1) && !eq_speaker_device("CODEC_DMA-LPAIF_WSA-RX-0",7,&dg,&dc1));
 /* Graphs map to IDs 14..17. */
 struct eq_keys keys;
 for(u32 i=0;i<FITELITE0409_EQ_GRAPH_PATTERN_COUNT;i++){keys_for(&fitelite0409_eq_graph_patterns[i],&keys);CHECK(route_profile(&keys)==(int)(EQ_FITELITE_PROFILE_BASE+fitelite0409_eq_graph_patterns[i].profile));keys.value[0]^=0x100;CHECK(route_profile(&keys)==-1);}
 CHECK(eq_profile_is_ull(14) && eq_profile_is_ull(15) && !eq_profile_is_ull(16) && !eq_profile_is_ull(17));
 CHECK(eq_profile_group(14)==EQ_GROUP_ULL && eq_profile_group(15)==EQ_GROUP_ULL && eq_profile_group(16)==EQ_GROUP_MEDIA && eq_profile_group(17)==EQ_GROUP_PRIMARY);
 CHECK(eq_profile(14)->miid==0x4a1a && eq_profile(15)->miid==0x4a1b && eq_profile(16)->miid==0x40e5 && eq_profile(17)->miid==0x40e6);
 u32 ex,ga;eq_factory_modules(14,&ex,&ga);CHECK(ex==0x49fb && !ga);eq_factory_modules(16,&ex,&ga);CHECK(ex==0x4017 && ga==0x49f9);eq_factory_modules(17,&ex,&ga);CHECK(ex==0x40cc && !ga);
 /* S mini IDs are refused on the FIT, and FIT IDs on the S mini. */
 reset(13);CHECK(!run(0,&(struct eq_spec){0}) && !gets && !sets);
 eq_device=EQ_DEVICE_SMINI0123;reset(16);CHECK(!run(0,&(struct eq_spec){0}) && !gets && !sets);CHECK(!new_record(&snap.id,&snap.routes[0]));
 eq_device=EQ_DEVICE_FITELITE0409;
 struct eq_spec flat={0},cut={4,{0},1,-1},ten={4,{12,11,3,-1,-12,0,2,0,-2,1},0,0};
 for(u32 flags=0;flags<=24;flags+=8){
  eq_factory_flags=flags;
  /* ULL: the added stage, channels off and no stage; the EQ switches the channels on and loads only its own stages. */
  for(u32 profile=14;profile<=15;profile++){
   reset(profile);struct eq_state baseline=actual;
   CHECK(get32(baseline.param[0].data)==1 && baseline.param[1].size==16 && !get32(baseline.param[1].data+12) && baseline.param[3].size==28);
   CHECK(run(0,&flat) && !sets && !saves);
   CHECK(run(1,&ten) && prewrite_blocked && sets==2 && set_indices[0]==3 && set_indices[1]==1);
   const unsigned char *en=actual.param[1].data;CHECK(get32(en)==1 && get32(en+4)==6 && !get32(en+8) && get32(en+12)==1);
   const unsigned char *cfg=actual.param[3].data;CHECK(config_shape(cfg,actual.param[3].size) && get32(cfg)==1 && get32(cfg+4)==6 && get16(cfg+14)==11 && actual.param[3].size==16+22*11+2);
   CHECK(get32(cfg+16)==(u32)dmg_eq_v2_auto_headroom_q30[29]);
   CHECK(value_equal(&actual.param[0],&baseline.param[0]) && value_equal(&actual.param[2],&baseline.param[2]));
   sets=0;CHECK(run(2,&flat) && state_equal(&actual,&baseline) && !find_record(&snap.id,&snap.routes[0]));
   reset(profile);actual.param[1].data[12]=1;CHECK(!run(1,&ten) && !sets);
  }
  /* Media: off at the factory with a dormant pregain; its factory stages are not kept. */
  reset(16);struct eq_state baseline=actual;
  CHECK(get32(baseline.param[0].data)==0 && baseline.param[2].size==16 && get32(baseline.param[2].data+12)==67243082U && baseline.param[3].size==104);
  CHECK(run(1,&cut) && prewrite_blocked && get32(actual.param[0].data)==1);
  const unsigned char *cfg=actual.param[3].data;CHECK(config_shape(cfg,actual.param[3].size) && get32(cfg)==1 && get32(cfg+4)==6 && get16(cfg+14)==11 && actual.param[3].size==260);
  CHECK(get32(cfg+16)==(u32)(((u64)(u32)dmg_eq_v2_manual_headroom_q30[1]*2143197244U)>>30));
  CHECK(value_equal(&actual.param[2],&baseline.param[2]));
  sets=0;CHECK(run(2,&flat) && state_equal(&actual,&baseline) && !find_record(&snap.id,&snap.routes[0]));
  /* Primary keeps the four stages of the selected calibration (the first one unity under bit 8), then ours. */
  reset(17);baseline=actual;
  CHECK(get32(baseline.param[0].data)==1 && get32(baseline.param[2].data+12)==(flags&16?134217728U:67243082U) && baseline.param[3].size==104 && get16(baseline.param[3].data+14)==4);
  CHECK((get32(baseline.param[3].data+16)==1073741824U)==!!(flags&8));
  CHECK(run(1,&ten) && sets==1 && set_indices[0]==3);
  cfg=actual.param[3].data;CHECK(config_shape(cfg,actual.param[3].size) && get16(cfg+14)==15 && actual.param[3].size==16+22*15+2);
  for(u32 i=0;i<4;i++){CHECK(!memcmp(cfg+16+i*20,baseline.param[3].data+16+i*20,20));CHECK(get16(cfg+16+15*20+i*2)==get16(baseline.param[3].data+16+4*20+i*2));}
  sets=0;CHECK(run(2,&flat) && sets==1 && state_equal(&actual,&baseline));
  reset(17);actual.param[3].data[20]^=1;CHECK(!run(1,&ten) && !sets);
 }
 /* 0.13.5: an Ultra low latency stream moved to the headphones and back carries the speaker's own key at
  * its output interface (read on the FIT Elite 2026-12-29, session 126). Accepted on the FIT Elite only,
  * and only as exactly that one key; no keys there is accepted on every device, as before. */
 {u32 kept=eq_device;struct eq_keys none,speaker,headphones,other,two,three,calibration;memset(&none,0,sizeof(none));
  speaker=none;speaker.n=1;speaker.key[0]=0xa2000000;speaker.value[0]=0xa2000001;
  headphones=speaker;headphones.value[0]=0xa2000002;other=speaker;other.key[0]=0xac000000;other.value[0]=0xac000002;
  two=speaker;two.n=2;two.key[1]=0xac000000;two.value[1]=0xac000002;three=two;three.n=3;three.key[2]=0xa1000000;three.value[2]=0xa1000011;
  calibration=none;calibration.n=1;calibration.key[0]=0xd2000000;
  for(u32 device=EQ_DEVICE_UNSELECTED;device<=EQ_DEVICE_DS1226;device++){eq_device=device;int fit=device==EQ_DEVICE_FITELITE0409;
   CHECK(ull_interface_keys_supported(&none,&none));
   CHECK(ull_interface_keys_supported(&speaker,&none)==fit);
   CHECK(!ull_interface_keys_supported(&headphones,&none) && !ull_interface_keys_supported(&other,&none));
   CHECK(!ull_interface_keys_supported(&two,&none) && !ull_interface_keys_supported(&three,&none));
   CHECK(!ull_interface_keys_supported(&none,&calibration) && !ull_interface_keys_supported(&speaker,&calibration));
  }
  CHECK(EQ_DEVICE_DS1226==8 && EQ_DEVICE_FITELITE0409==5);eq_device=kept;
 }
 puts("FITELITE_NATIVE_CHECKS_PASSED");return 0;
}
'''


class FitEliteNativeTests(unittest.TestCase):
    def run_harness(self, source):
        with tempfile.TemporaryDirectory(prefix='fit-eq-') as directory:
            folder = Path(directory); c = folder / 'test.c'; binary = folder / 'test'; c.write_text(source)
            subprocess.run(['gcc', '-std=c11', '-O1', '-g', '-fsanitize=address,undefined',
                            '-fno-omit-frame-pointer', '-Wno-unused-function', '-I', str(ROOT / 'tools/native'),
                            str(c), '-ldl', '-o', str(binary)], check=True)
            result = subprocess.run([str(binary)], capture_output=True, text=True, timeout=30)
            self.assertEqual(result.returncode, 0, result.stderr + result.stdout[-4000:])
            return result.stdout

    def test_guard_discovery_graphs_writes_and_restore(self):
        prefix = TRANSACTIONS.split('int main(void){', 1)[0]
        prefix = prefix.replace('#include "EQ_NATIVE_SOURCE"', DEVICE_MOCKS + FIT_LIBRARIES + '\n#include "EQ_NATIVE_SOURCE"')
        prefix = prefix.replace('dmg_eq_profiles[snap.routes[0].profile].miid', 'eq_profile(snap.routes[0].profile)->miid')
        text = self.run_harness((prefix + MAIN).replace('EQ_NATIVE_SOURCE', str(ROOT / 'tools/native/system_eq.c')))
        self.assertIn('FITELITE_NATIVE_CHECKS_PASSED', text)

    def test_generated_tables_are_current(self):
        text, proof = fitgen.render_header()
        self.assertEqual((ROOT / 'tools/native/eq_fitelite_profiles.h').read_text(), text)
        self.assertEqual(proof['expected_global_profile_indexes'], [14, 15, 16, 17])
        self.assertEqual(len(proof['accepted_calibrations']), 32)
        self.assertEqual([c['ull_stage'] for c in proof['accepted_calibrations']], [False] + [True] * 31)

    def test_app_backend_offers_the_eq_on_the_fit_elite(self):
        source = (ROOT / 'app/src/main/assets/payload/system_eq.sh').read_text()
        body = source.split('eq_supported() {', 1)[1].split('\n}', 1)[0]
        self.assertIn('fitelite0409) return 0;;', body)

    def test_helper_loads_the_system_binder_first_on_the_fit_elite_only(self):
        # Android 16 has no VNDK: /vendor/lib64 first binds the system libbinder_ndk.so to the
        # vendor libbinder.so and libagmclient.so fails to load (client_symbols_unavailable).
        source = (ROOT / 'app/src/main/assets/payload/system_eq.sh').read_text()
        rule = source.split('eq_library_path() {', 1)[1].split('\n}', 1)[0]
        self.assertIn("= '01.00_20260409_private_user:Pocket FIT Elite:' ]; then", rule)
        self.assertIn("printf '%s' /system/lib64:/vendor/lib64", rule)
        self.assertIn("else printf '%s' /vendor/lib64:/apex/com.android.vndk.v33/lib64:/system/lib64; fi", rule)
        # Both the EQ helper and the route monitor use it. Since 2026-12-29 the worker hands the
        # helper the value its last full round took from this same rule; every command of the app
        # has no such value and asks the rule (test_system_eq_worker pins the path of every round).
        self.assertEqual(source.count('LD_LIBRARY_PATH=$(eq_library_path) '), 1)
        self.assertEqual(source.count('LD_LIBRARY_PATH=${EQ_WORKER_LIBRARY_PATH:-$(eq_library_path)} '), 1)
        self.assertEqual(source.count('EQ_WORKER_LIBRARY_PATH=$(eq_library_path)\n'), 1)
        self.assertEqual(source.count('LD_LIBRARY_PATH='), 2)
        self.assertNotIn('LD_LIBRARY_PATH=/vendor', source)

    def test_moved_ull_stream_rule_is_the_only_change_to_the_route_check(self):
        source = (ROOT / 'tools/native/eq_discovery.h').read_text()
        # The Ultra low latency branch asks the one function; the other paths' rule is as it was.
        self.assertIn('    if(eq_profile_is_ull(r.profile)){if(!ull_interface_keys_supported(&r.agkv,&r.ackv))reasons|=EQ_REJECT_AIF_KEYS;}'
                      'else if(r.ackv.n!=1 || r.ackv.key[0]!=0xd2000000 || r.agkv.n!=2 || !key_equals(&r.agkv,0xa2000000,0xa2000001) || '
                      '!key_equals(&r.agkv,0xac000000,0xac000002))reasons|=EQ_REJECT_AIF_KEYS;\n', source)
        self.assertEqual(source.count('ull_interface_keys_supported('), 2)
        rule = source.split('static int ull_interface_keys_supported(', 1)[1].split('\n}\n', 1)[0]
        self.assertIn(' if(calibration->n)return 0;\n if(!graph->n)return 1;\n'
                      ' return eq_device==EQ_DEVICE_FITELITE0409 && graph->n==1 && graph->key[0]==0xa2000000U && graph->value[0]==0xa2000001U;', rule)
        # What was read on the device is kept with the fix.
        note = (ROOT / 'diagnostics/fit-elite-unplug-20261229/findings.txt').read_text()
        self.assertIn('reason_flags=8 (EQ_REJECT_AIF_KEYS)', note)
        # The two moments of the device's audio log that show it (an excerpt; the full log is not kept in the sources).
        log = (ROOT / 'diagnostics/fit-elite-unplug-20261229/session-126-keys.txt').read_text()
        moved = log.split('Setting metadata for sess_id 126, aif id 16')
        self.assertEqual(len(moved), 3)  # once when it left the speakers, once when it came back
        self.assertIn('GKV size:0', moved[1][:400])
        self.assertIn('GKV size:1', moved[2][:400])
        self.assertIn('key:0xa2000000, value:0xa2000001', moved[2][:400])

    def test_library_path_by_device(self):
        source = (ROOT / 'app/src/main/assets/payload/system_eq.sh').read_text()
        rule = 'eq_library_path() {' + source.split('eq_library_path() {', 1)[1].split('\n}', 1)[0] + '\n}\n'
        for build, model, kind, expected in (
                ('01.00_20260409_private_user', 'Pocket FIT Elite', '', '/system/lib64:/vendor/lib64'),
                ('01.00_20260409_private_user', 'Pocket FIT Elite', 'AR16', '/vendor/lib64:/apex/com.android.vndk.v33/lib64:/system/lib64'),
                ('01.00_20260123_private_user', 'Pocket S mini', 'AR16', '/vendor/lib64:/apex/com.android.vndk.v33/lib64:/system/lib64'),
                ('01.00_20250708_private_user', 'Pocket DMG', 'AR02', '/vendor/lib64:/apex/com.android.vndk.v33/lib64:/system/lib64')):
            getprop = ('getprop() { case "$1" in ro.build.display.id) echo "%s";; ro.product.model) echo "%s";; '
                       'ro.product.device.type) echo "%s";; esac; }\n' % (build, model, kind))
            out = subprocess.run(['sh', '-c', getprop + rule + 'eq_library_path'], capture_output=True, text=True).stdout
            self.assertEqual(out, expected, model)

class FitEliteExpanderLayoutTests(unittest.TestCase):
    """The live expander read accepts the FIT Elite's own MBDRC layouts on the Elite only."""

    run_harness = FitEliteNativeTests.run_harness

    def test_elite_layouts_read_on_the_elite_only(self):
        import struct
        from fitelite_mbdrc_reads import PRIMARY, ULL1

        def stock(payload):
            bands = struct.unpack_from('<I', payload)[0]
            data = bytearray(payload)
            struct.pack_into('<h', data, 20 + 4 * bands + 44 + 12, -2)
            return bytes(data)

        def header_one(payload):
            data = bytearray(payload)
            struct.pack_into('<I', data, 4, 1)
            return bytes(data)

        def array(name, payload):
            return f'static const unsigned char {name}[]={{{",".join(str(b) for b in payload)}}};\n'

        arrays = (array('primary', PRIMARY) + array('ull1', ULL1) + array('primary_stock', stock(PRIMARY))
                  + array('ull1_stock', stock(ULL1)) + array('ull1_header_one', header_one(ULL1)))
        main = arrays + r'''
int main(void){
 eq_device=EQ_DEVICE_FITELITE0409;
 CHECK(mbdrc_expander_state(primary,sizeof primary)==1);
 CHECK(mbdrc_expander_state(ull1,sizeof ull1)==1);
 CHECK(mbdrc_expander_state(primary_stock,sizeof primary_stock)==0);
 CHECK(mbdrc_expander_state(ull1_stock,sizeof ull1_stock)==0);
 CHECK(mbdrc_expander_state(primary,sizeof primary-4)==-1);
 CHECK(mbdrc_expander_state(ull1,sizeof ull1-1)==-1);
 const u32 others[]={EQ_DEVICE_SMINI0123,EQ_DEVICE_EVO0708,EQ_DEVICE_DMG0708,EQ_DEVICE_DMG0303};
 for(u32 i=0;i<4;i++){eq_device=others[i];
  CHECK(mbdrc_expander_state(primary,sizeof primary)==-1);
  CHECK(mbdrc_expander_state(ull1,sizeof ull1)==-1);
  CHECK(mbdrc_expander_state(ull1_header_one,sizeof ull1_header_one)==1);}
 puts("FITELITE_EXPANDER_LAYOUTS_PASSED");return 0;
}
'''
        prefix = TRANSACTIONS.split('int main(void){', 1)[0]
        prefix = prefix.replace('#include "EQ_NATIVE_SOURCE"', DEVICE_MOCKS + FIT_LIBRARIES + '\n#include "EQ_NATIVE_SOURCE"')
        text = self.run_harness((prefix + main).replace('EQ_NATIVE_SOURCE', str(ROOT / 'tools/native/system_eq.c')))
        self.assertIn('FITELITE_EXPANDER_LAYOUTS_PASSED', text)


if __name__ == '__main__':
    unittest.main()
