"""Pocket S2 Pro Speaker EQ: device isolation, discovery constants, stage wire formats and restore.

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
import eq_generate_s2pro_fixtures as s2pro  # noqa: E402
from patch_mbdrc_expander import Acdb  # noqa: E402

CONFIG = ROOT / 'app/src/main/assets/payload/config/s2pro1126'
SOURCE = ROOT / 'diagnostics/pocket-s2-pro-20261214/QRD_acdb_cal.acdb'
# The expander modules the helper reads back: Primary, both ULL, Media.
EXPANDERS = ((0xb0000025, 0x40cc), (0xb000004c, 0x411d), (0xb000004d, 0x4343), (0xb0000008, 0x4350))


def expander_payloads(path):
    """Every distinct MBDRC configuration of the four modules in one calibration file."""
    found = []
    for row in Acdb(path.read_bytes()).calibrations():
        if (row.subgraph, row.instance) in EXPANDERS and row.parameter == 0x08001028 and row.payload not in found:
            found.append(row.payload)
    return found


def c_array(name, payloads):
    text = f'static const u32 {name}_n={len(payloads)};\n'
    text += f'static const u32 {name}_size[]={{' + ','.join(str(len(p)) for p in payloads) + '};\n'
    for index, payload in enumerate(payloads):
        text += f'static const unsigned char {name}_{index}[]={{' + ','.join(map(str, payload)) + '};\n'
    text += f'static const unsigned char *{name}[]={{' + ','.join(f'{name}_{i}' for i in range(len(payloads))) + '};\n'
    return text

MAIN = r'''
static int keys_for(const struct dmg_eq_graph_pattern *p,struct eq_keys *keys){memset(keys,0,sizeof(*keys));keys->n=p->keycount;for(u32 k=0;k<keys->n;k++){keys->key[k]=p->key[k];keys->value[k]=p->value[k];}return 1;}
int main(void){
 CHECK(EQ_ACE_PROFILE_BASE==18 && EQ_S2PRO_PROFILE_BASE==24 && EQ_S2PRO_ULL1_PROFILE==24 && EQ_S2PRO_ULL2_PROFILE==25 && EQ_S2PRO_MEDIA_PROFILE==26 && EQ_S2PRO_PRIMARY_PROFILE==27 && EQ_PROFILE_COUNT==32);
 /* The S2 Pro's own four libraries (read on the device 2026-12-14). */
 static const char *own[4]={"b64bcb27fc26d8c5f4688ce00ae0850fde59019f697882013527b7155071d9d6","6dcbe98d127d22dc1b94d74656ecb6adea10e81f4667eb6640b29b08989beefd","ac1c76711622b9388b72e50d19731e3f4edbddfec8b10eca160772121af8aee1","e40e31fc1f2432dbf9be42472b8fbad49af84ed2d7c4520baa48f820c0b1b391"};
 static const char *kalama[4]={"211cf2758d648ad2477c3bddc805f89a7e31db9c4c691a60d2cac0bb3bb8d1cb","e66438ef0743582700cf82a6d9feea9b69f715655c672a5b54f069ea89080374","04ff78634b6c8b20a1284265638d046a03935fb7e63fa882370634f7ce686611","00fd59b33a3027e6be2752df3cab4acea3d3df112e5e0dfed4e618cacdf88cba"};
 for(int i=0;i<4;i++)test_hashes[i]=own[i];
 test_model="Pocket S2 Pro";test_type="";test_build="01.00_20251126_private_user";
 u32 files=0;
 for(u32 i=0;i<EQ_FACTORY_DSP_HASH_COUNT;i++){
  const struct eq_factory_dsp_hash *e=&eq_factory_dsp_hashes[i];test_hashes[4]=e->sha256;eq_device=EQ_DEVICE_UNSELECTED;
  if(strcmp(e->profile,"s2pro1126")){CHECK(!support_guard());continue;}
  files++;CHECK(support_guard() && eq_device==EQ_DEVICE_S2PRO1126 && eq_factory_flags==(e->mask&24u));
  CHECK(!strcmp(eq_device_name(),"s2pro1126"));
  for(u32 p=0;p<EQ_PROFILE_COUNT;p++)CHECK(eq_profile_allowed(p)==(p>=EQ_S2PRO_PROFILE_BASE && p<EQ_DS_PROFILE_BASE));
  /* Same image, other firmware, model or type: refused. */
  static const char *builds[]={"01.00_20250708_private_user","01.00_20260303_private_user","01.00_20260123_private_user","01.00_20260409_private_user","01.00_20250728_private_user","01.00_20251126_private_user_x"};
  for(u32 b=0;b<6;b++){test_build=builds[b];eq_device=EQ_DEVICE_UNSELECTED;CHECK(!support_guard());}test_build="01.00_20251126_private_user";
  static const char *models[]={"Pocket DMG","Pocket S2","Pocket S mini","Pocket ACE","Pocket EVO","Pocket FIT Elite"};
  for(u32 m=0;m<6;m++){test_model=models[m];eq_device=EQ_DEVICE_UNSELECTED;CHECK(!support_guard());}test_model="Pocket S2 Pro";
  static const char *types[]={"AR10","AR02","AR06","AR07","AR16"};
  for(u32 t=0;t<5;t++){test_type=types[t];eq_device=EQ_DEVICE_UNSELECTED;CHECK(!support_guard());}test_type="";
 }
 CHECK(files==64); /* 32, and the same 32 with mask bit 32 */
 /* Any one library changed, or the kalama devices' libraries: refused. */
 for(u32 j=0;j<EQ_FACTORY_DSP_HASH_COUNT;j++)if(!strcmp(eq_factory_dsp_hashes[j].profile,"s2pro1126")){test_hashes[4]=eq_factory_dsp_hashes[j].sha256;break;}
 for(int i=0;i<4;i++){test_hashes[i]="0000000000000000000000000000000000000000000000000000000000000000";eq_device=EQ_DEVICE_UNSELECTED;CHECK(!support_guard());
  test_hashes[i]=kalama[i];eq_device=EQ_DEVICE_UNSELECTED;CHECK(!support_guard());test_hashes[i]=own[i];}
 eq_device=EQ_DEVICE_UNSELECTED;CHECK(support_guard());
 /* The kalama devices do not accept the S2 Pro's libraries. */
 test_model="Pocket S mini";test_type="AR16";test_build="01.00_20260123_private_user";
 for(u32 j=0;j<EQ_FACTORY_DSP_HASH_COUNT;j++)if(!strcmp(eq_factory_dsp_hashes[j].profile,"smini0123")){test_hashes[4]=eq_factory_dsp_hashes[j].sha256;eq_device=EQ_DEVICE_UNSELECTED;CHECK(!support_guard());break;}
 /* Discovery constants read on the device: pool pointer, HAL names, speaker backend AIF 11 with no device calibration key. */
 struct eq_keys dg={1,{0xa2000000},{0xa2000001}},dc0={0},dc1={1,{0xa9000000},{2}},other={1,{0xa2000000},{0xa2000002}};
 eq_device=EQ_DEVICE_S2PRO1126;
 CHECK(eq_session_pool_offset()==0x2deb8 && !strcmp(eq_hal_command(),"/vendor/bin/hw/android.hardware.audio.service_64") && !strcmp(eq_hal_pid_property(),"init.svc_debug_pid.vendor.audio-hal") && !strcmp(eq_hal_state_property(),"init.svc.vendor.audio-hal"));
 CHECK(eq_speaker_device("CODEC_DMA-LPAIF_WSA-RX-0",11,&dg,&dc0));
 CHECK(!eq_speaker_device("CODEC_DMA-LPAIF_WSA-RX-0",7,&dg,&dc0) && !eq_speaker_device("CODEC_DMA-LPAIF_WSA-RX-0",9,&dg,&dc0) && !eq_speaker_device("CODEC_DMA-LPAIF_WSA-RX-0",11,&dg,&dc1) && !eq_speaker_device("CODEC_DMA-LPAIF_WSA-RX-0",7,&dg,&dc1));
 CHECK(!eq_speaker_device("CODEC_DMA-LPAIF_WSA-RX-1",11,&dg,&dc0) && !eq_speaker_device("MI2S-LPAIF-RX-SECONDARY",11,&dg,&dc0) && !eq_speaker_device("CODEC_DMA-LPAIF_WSA-RX-0",11,&other,&dc0));
 /* The other devices keep theirs and refuse the S2 Pro's. */
 eq_device=EQ_DEVICE_SMINI0123;CHECK(eq_session_pool_offset()==0x2ac88 && eq_speaker_device("CODEC_DMA-LPAIF_WSA-RX-0",7,&dg,&dc1) && !eq_speaker_device("CODEC_DMA-LPAIF_WSA-RX-0",11,&dg,&dc0));
 eq_device=EQ_DEVICE_ACE0728;CHECK(eq_session_pool_offset()==0x2ac88 && !eq_speaker_device("CODEC_DMA-LPAIF_WSA-RX-0",11,&dg,&dc0));
 eq_device=EQ_DEVICE_FITELITE0409;CHECK(eq_session_pool_offset()==0x34368 && !eq_speaker_device("CODEC_DMA-LPAIF_WSA-RX-0",11,&dg,&dc0));
 /* Graphs: ULL, Media and Primary map to IDs 24..27. */
 eq_device=EQ_DEVICE_S2PRO1126;struct eq_keys keys;
 for(u32 i=0;i<S2PRO1126_EQ_GRAPH_PATTERN_COUNT;i++){keys_for(&s2pro1126_eq_graph_patterns[i],&keys);CHECK(route_profile(&keys)==(int)(EQ_S2PRO_PROFILE_BASE+s2pro1126_eq_graph_patterns[i].profile));keys.value[0]^=0x100;CHECK(route_profile(&keys)==-1);}
 /* The route read on the device while music played: direct PCM, instance 1, speaker, device-PP. */
 struct eq_keys played={4,{0xa1000000,0xa2000000,0xab000000,0xac000000},{0xa100000f,0xa2000001,1,0xac000002}};CHECK(route_profile(&played)==(int)EQ_S2PRO_MEDIA_PROFILE);
 CHECK(eq_profile_is_ull(24) && eq_profile_is_ull(25) && !eq_profile_is_ull(26) && !eq_profile_is_ull(27));
 CHECK(eq_profile_group(24)==EQ_GROUP_ULL && eq_profile_group(25)==EQ_GROUP_ULL && eq_profile_group(26)==EQ_GROUP_MEDIA && eq_profile_group(27)==EQ_GROUP_PRIMARY && eq_profile_group(32)==EQ_GROUP_COUNT);
 CHECK(eq_profile(24)->miid==0x433c && eq_profile(24)->sg==0xb000004c && eq_profile(25)->miid==0x433e && eq_profile(25)->sg==0xb000004d);
 CHECK(eq_profile(26)->miid==0x40e5 && eq_profile(26)->sg==0xb0000008 && eq_profile(26)->expected_enabled==0);
 CHECK(eq_profile(27)->miid==0x433b && eq_profile(27)->sg==0xb0000025 && eq_profile(27)->expected_enabled==1 && !eq_profile(32));
 /* Read-only factory modules: the expanders the patcher edits and the one Media Gain block. */
 u32 ex,ga;
 eq_factory_modules(24,&ex,&ga);CHECK(ex==0x411d && !ga);eq_factory_modules(25,&ex,&ga);CHECK(ex==0x4343 && !ga);
 eq_factory_modules(26,&ex,&ga);CHECK(ex==0x4350 && ga==0x4337);eq_factory_modules(27,&ex,&ga);CHECK(ex==0x40cc && !ga);
 /* Expander read-back on the real records: factory in the stock file, neutral with all three expander switches. */
 CHECK(stock_expanders_n==4 && neutral_expanders_n==4);
 for(u32 i=0;i<stock_expanders_n;i++){CHECK(mbdrc_expander_state(stock_expanders[i],stock_expanders_size[i])==0);CHECK(mbdrc_expander_state(neutral_expanders[i],neutral_expanders_size[i])==1);
  CHECK(mbdrc_expander_state(stock_expanders[i],stock_expanders_size[i]-4)==-1);}
 /* The 10-band records with a zero second header word are the S2 Pro's alone. */
 eq_device=EQ_DEVICE_SMINI0123;u32 refused=0;for(u32 i=0;i<stock_expanders_n;i++)if(stock_expanders_size[i]==1136){CHECK(mbdrc_expander_state(stock_expanders[i],stock_expanders_size[i])==-1);refused++;}CHECK(refused==2);
 /* Other devices' IDs are refused on the S2 Pro, and S2 Pro IDs on them. */
 eq_device=EQ_DEVICE_S2PRO1126;
 for(u32 p=0;p<EQ_S2PRO_PROFILE_BASE;p++){reset(p);CHECK(!run(0,&(struct eq_spec){0}) && !gets && !sets);}
 static const u32 devices[]={EQ_DEVICE_EVO0708,EQ_DEVICE_DMG0708,EQ_DEVICE_DMG0303,EQ_DEVICE_SMINI0123,EQ_DEVICE_FITELITE0409,EQ_DEVICE_ACE0728};
 for(u32 d=0;d<6;d++)for(u32 p=EQ_S2PRO_PROFILE_BASE;p<EQ_DS_PROFILE_BASE;p++){eq_device=EQ_DEVICE_S2PRO1126;reset(p);eq_device=devices[d];CHECK(!run(0,&(struct eq_spec){0}) && !gets && !sets);CHECK(!new_record(&snap.id,&snap.routes[0]));}
 eq_device=EQ_DEVICE_S2PRO1126;
 struct eq_spec flat={0},cut={4,{0},1,-1},bass={4,{12,12,0,0,0,0,0,0,0,0},0,0},ten={4,{12,11,3,-1,-12,0,2,0,-2,1},0,0};
 for(u32 flags=0;flags<=24;flags+=8){
  eq_factory_flags=flags;
  /* Media 0x40e5: off, its one L+R channel record already on, a dormant pregain and four dormant
   * factory stages. The first write replaces the stages with ours, compensated, then switches it on. */
  reset(26);struct eq_state baseline=actual;
  CHECK(get32(baseline.param[0].data)==0 && baseline.param[1].size==16 && baseline.param[3].size==104 && get16(baseline.param[3].data+14)==4);
  CHECK(baseline.param[2].size==16 && get32(baseline.param[2].data+12)==67243082U);
  CHECK(run(0,&flat) && !sets && !saves);
  CHECK(run(1,&cut) && prewrite_blocked);
  CHECK(sets==2 && set_indices[0]==3 && set_indices[1]==0);
  CHECK(get32(actual.param[0].data)==1);
  CHECK(value_equal(&actual.param[1],&baseline.param[1]) && value_equal(&actual.param[2],&baseline.param[2]));
  const unsigned char *cfg=actual.param[3].data;CHECK(config_shape(cfg,actual.param[3].size));
  CHECK(actual.param[3].size==260 && get32(cfg)==1 && get32(cfg+4)==6 && !get32(cfg+8) && get16(cfg+14)==11);
  CHECK(get32(cfg+16)==(u32)(((u64)(u32)dmg_eq_v2_manual_headroom_q30[1]*2143197244U)>>30));
  struct eq_record *r=find_record(&snap.id,&snap.routes[0]);CHECK(r && r->reserved==flags && !r->pending && !r->blocked);
  sets=0;CHECK(run(1,&bass) && sets==1 && set_indices[0]==3);
  CHECK(get32(actual.param[3].data+16)==(u32)(((u64)(u32)dmg_eq_v2_auto_headroom_q30[24]*2143197244U)>>30));
  /* Restore: global off first, then the stock filter. */
  sets=0;CHECK(run(2,&flat) && sets==2 && set_indices[0]==0 && set_indices[1]==3);
  CHECK(state_equal(&actual,&baseline) && !find_record(&snap.id,&snap.routes[0]));
  /* A failed SET stays owned; OFF restores the stock bytes. */
  reset(26);fault=1;CHECK(!run(1,&ten) && sets==1 && find_record(&snap.id,&snap.routes[0])->blocked);
  fault=0;CHECK(!run(1,&cut) && sets==1);CHECK(run(2,&flat) && state_equal(&actual,&baseline));
  /* An unexpected live pregain or filter is unknown: nothing is written. */
  reset(26);actual.param[2].data[12]^=1;CHECK(!run(1,&cut) && !sets);
  reset(26);actual.param[3].data[20]^=1;CHECK(!run(1,&cut) && !sets);
  /* Primary 0x433b keeps the factory stage of the selected calibration (the bass shelf, or the
   * unity stage under the bass flag), then ours; unity pregain, never written, no compensation. */
  reset(27);baseline=actual;
  CHECK(get32(baseline.param[0].data)==1 && baseline.param[1].size==16);
  CHECK(get32(baseline.param[2].data+12)==134217728U);
  CHECK(baseline.param[3].size==40 && get16(baseline.param[3].data+14)==1);
  CHECK((!memcmp(baseline.param[3].data,eq_factory_smini_primary_bypass_config,40))==((flags&8)!=0));
  CHECK(run(0,&flat) && !sets && !saves);
  CHECK(run(1,&ten) && sets==1 && set_indices[0]==3 && prewrite_blocked);
  cfg=actual.param[3].data;CHECK(config_shape(cfg,actual.param[3].size));
  CHECK(get32(cfg)==1 && get32(cfg+4)==6 && !get32(cfg+8) && get16(cfg+14)==12 && actual.param[3].size==16+22*12);
  CHECK(!memcmp(cfg+16,baseline.param[3].data+16,20) && get16(cfg+16+12*20)==get16(baseline.param[3].data+36));
  CHECK(get32(cfg+36)==(u32)dmg_eq_v2_auto_headroom_q30[29]);
  for(u32 k=0;k<3;k++)CHECK(value_equal(&actual.param[k],&baseline.param[k]));
  sets=0;CHECK(run(2,&flat) && sets==1 && state_equal(&actual,&baseline) && !find_record(&snap.id,&snap.routes[0]));
  reset(27);actual.param[3].data[20]^=1;CHECK(!run(1,&ten) && !sets);
  reset(27);actual.param[2].data[12]^=1;CHECK(!run(1,&ten) && !sets);
  /* ULL keeps its factory stage unless the bass flag bypassed it, as on the DMG. */
  for(u32 profile=24;profile<=25;profile++){reset(profile);baseline=actual;CHECK(baseline.param[3].size==(flags&8?76:40));CHECK(run(1,&ten) && sets==1 && set_indices[0]==3);
   CHECK(actual.param[3].size==(flags&8?296:316));CHECK(run(2,&flat) && state_equal(&actual,&baseline));}
 }
 puts("S2PRO_NATIVE_CHECKS_PASSED");return 0;
}
'''


class S2ProNativeTests(unittest.TestCase):
    def run_harness(self, source):
        with tempfile.TemporaryDirectory(prefix='s2pro-eq-') as directory:
            folder = Path(directory); c = folder / 'test.c'; binary = folder / 'test'; c.write_text(source)
            subprocess.run(['gcc', '-std=c11', '-O1', '-g', '-fsanitize=address,undefined',
                            '-fno-omit-frame-pointer', '-Wno-unused-function', '-I', str(ROOT / 'tools/native'),
                            str(c), '-ldl', '-o', str(binary)], check=True)
            result = subprocess.run([str(binary)], capture_output=True, text=True, timeout=30)
            self.assertEqual(result.returncode, 0, result.stderr + result.stdout[-4000:])
            return result.stdout

    def test_guard_discovery_graphs_writes_and_restore(self):
        stock, neutral = expander_payloads(SOURCE), expander_payloads(CONFIG / 'QRD_DVT_acdb_cal.expander_7.acdb')
        self.assertEqual(sorted(map(len, stock)), [128, 232, 1136, 1136])
        arrays = c_array('stock_expanders', stock) + c_array('neutral_expanders', neutral)
        prefix = TRANSACTIONS.split('int main(void){', 1)[0]
        prefix = prefix.replace('#include "EQ_NATIVE_SOURCE"', DEVICE_MOCKS + '\n#include "EQ_NATIVE_SOURCE"')
        prefix = prefix.replace('dmg_eq_profiles[snap.routes[0].profile].miid', 'eq_profile(snap.routes[0].profile)->miid')
        text = self.run_harness((prefix + arrays + MAIN).replace('EQ_NATIVE_SOURCE', str(ROOT / 'tools/native/system_eq.c')))
        self.assertIn('S2PRO_NATIVE_CHECKS_PASSED', text)

    def test_generated_tables_are_current(self):
        text, proof = s2pro.render_header()
        self.assertEqual((ROOT / 'tools/native/eq_s2pro_profiles.h').read_text(), text)
        self.assertEqual(proof['expected_global_profile_indexes'], [24, 25, 26, 27])
        self.assertEqual(len(proof['accepted_calibrations']), 64)
        self.assertIn('{"primary",0xb0000025,0x433b,1,', text)
        self.assertIn('{"media_shared",0xb0000008,0x40e5,0,', text)

    def test_app_backend_offers_the_eq_on_the_s2_pro(self):
        source = (ROOT / 'app/src/main/assets/payload/system_eq.sh').read_text()
        body = source.split('eq_supported() {', 1)[1].split('\n}', 1)[0]
        self.assertIn('s2pro1126) return 0;;', body)
        self.assertIn('Pocket S2 Pro 1126', body)


if __name__ == '__main__':
    unittest.main()
