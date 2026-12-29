"""Native factory options: exact stereo baseline, ownership and restore safety.

Host-only mocked transport and temporary journal files; never touches ADB.
"""
from pathlib import Path
import subprocess
import tempfile
import unittest

from test_system_eq_native import HARNESS as TRANSACTIONS
from test_system_eq_dmg_native import DEVICE_MOCKS
from test_system_eq_journal import HARNESS as JOURNALS

ROOT = Path(__file__).resolve().parents[1]

MAIN = r'''
int main(void){
 CHECK(sizeof(struct eq_journal)==118288 && sizeof(struct eq_journal_v1)==114704);
 test_hashes[0]="211cf2758d648ad2477c3bddc805f89a7e31db9c4c691a60d2cac0bb3bb8d1cb";
 test_hashes[1]="e66438ef0743582700cf82a6d9feea9b69f715655c672a5b54f069ea89080374";
 test_hashes[2]="04ff78634b6c8b20a1284265638d046a03935fb7e63fa882370634f7ce686611";
 test_hashes[3]="00fd59b33a3027e6be2752df3cab4acea3d3df112e5e0dfed4e618cacdf88cba";
 u32 accepted=0,rejected=0;
 for(u32 i=0;i<EQ_FACTORY_DSP_HASH_COUNT;i++){
  const struct eq_factory_dsp_hash *e=&eq_factory_dsp_hashes[i];
  int evo=!strcmp(e->profile,"evo0708"),dmg=!strcmp(e->profile,"0708"),smini=!strcmp(e->profile,"smini0123");
  test_model=evo?"Pocket EVO":smini?"Pocket S mini":"Pocket DMG";test_type=evo?"AR07":smini?"AR16":"AR02";
  test_build=smini?"01.00_20260123_private_user":"01.00_20250708_private_user";
  test_hashes[4]=e->sha256;eq_device=EQ_DEVICE_UNSELECTED;
  if(!evo && !dmg && !smini){CHECK(!support_guard());rejected++;continue;}
  CHECK(support_guard());CHECK(eq_factory_flags==(e->mask&24));accepted++;
  /* Repeated guards are stable, and another device's image cannot pass. */
  CHECK(support_guard());eq_device=EQ_DEVICE_UNSELECTED;
  test_model=evo?"Pocket DMG":"Pocket EVO";test_type=evo?"AR02":"AR07";
  CHECK(!support_guard());
 }
 /* 0303 images are refused here: this run reports firmware 0708. The S mini
  * accepts its own 32 images, on its own model, type and firmware only. */
 /* The FIT Elite's 32 images are refused too on these identities; the FIT Elite accepts them on
  * its own model, firmware and libraries only (test_system_eq_fitelite_native.py). */
 /* The ACE's 32 images are refused on these identities as well; the ACE accepts them on its own
  * model, type and firmware only (test_system_eq_ace_native.py). */
 /* 0.8.1: each of the five kalama profiles also has its 32 images with mask bit 32 (the ULL volume
  * stage without its unkeyed rows); the flags of such an image are those of mask - 32. */
 /* The S2 Pro's 64 images are refused on these identities as well; the S2 Pro accepts them on its
  * own model and firmware only (test_system_eq_s2pro_native.py). */
 /* 0.12.8: the DMG 0708's 64 images with the USB headphone filter stage (mask bit 64) are accepted
  * too, with the flags of mask & 24: the speaker graphs and their calibration are unchanged in them
  * (tools/patch_usb_stage.py proves that for each). */
 /* The Pocket DS's 64 images are refused on these identities as well; the Pocket DS accepts them
  * on its own model, type and firmware only (test_system_eq_ds_native.py). */
 CHECK(accepted==256 && rejected==288);test_build="01.00_20250708_private_user";
 eq_device=EQ_DEVICE_UNSELECTED;test_model="Pocket EVO";test_type="AR07";
 test_hashes[4]=dmg_eq_supported_acdb_sha256[0];CHECK(support_guard());
 for(u32 i=0;i<DMG_EQ_ACDB_HASH_COUNT;i++){test_hashes[4]=dmg_eq_supported_acdb_sha256[i];CHECK(support_guard() && !eq_factory_flags);}
 for(u32 i=0;i<EQ_FACTORY_DSP_HASH_COUNT;i++)if(!strcmp(eq_factory_dsp_hashes[i].profile,"evo0708") && (eq_factory_dsp_hashes[i].mask&24)){test_hashes[4]=eq_factory_dsp_hashes[i].sha256;CHECK(!support_guard() && !eq_factory_flags);}
 test_hashes[4]="0000000000000000000000000000000000000000000000000000000000000000";CHECK(!support_guard());
 struct eq_spec flat={0},ten={4,{12,11,3,-1,-12,0,2,0,-2,1},0,0},manual=ten,pilot={2,{0}};
 manual.headroom_mode=1;manual.preamp_half_db=-7;
 struct eq_state original,baseline,expected;u32 remaining;
 for(u32 profile=0;profile<EQ_PROFILE_COUNT;profile++){
  eq_device=profile<EQ_DMG_PROFILE_BASE?EQ_DEVICE_EVO0708:profile<EQ_SMINI_PROFILE_BASE?EQ_DEVICE_DMG0708:profile<EQ_FITELITE_PROFILE_BASE?EQ_DEVICE_SMINI0123:profile<EQ_ACE_PROFILE_BASE?EQ_DEVICE_FITELITE0409:profile<EQ_S2PRO_PROFILE_BASE?EQ_DEVICE_ACE0728:profile<EQ_DS_PROFILE_BASE?EQ_DEVICE_S2PRO1126:EQ_DEVICE_DS1226;
  eq_factory_flags=0;CHECK(build_state(profile,&flat,&original));
  for(u32 flags=0;flags<=24;flags+=8){
   eq_factory_flags=flags;reset(profile);baseline=actual;
   CHECK(run(0,&flat) && !sets && !saves);
   /* DMG Media with the Media gain flag is loaded with unity pregain; nothing else differs. */
   int unity=profile==EQ_DMG_PROFILE_BASE+3 && (flags&16);
   /* S mini Primary: the ULL bass flag loads a one-stage unity filter, the Media flag a unity pregain. */
   int sp=profile==EQ_SMINI_PRIMARY_PROFILE,spc=sp && (flags&8),spg=sp && (flags&16);
   /* FIT Elite Primary: bit 8 makes the first of its four stages unity, bit 16 the pregain unity. */
   int fp=profile==EQ_FITELITE_PRIMARY_PROFILE,fpc=fp && (flags&8),fpg=fp && (flags&16);
   if(fp){
    if(fpc)CHECK(baseline.param[3].size==104 && !memcmp(baseline.param[3].data,fitelite0409_eq_primary_bypass_config,104) && get32(baseline.param[3].data+16)==1073741824U);
    else CHECK(value_equal(&baseline.param[3],&original.param[3]) && original.param[3].size==104);
    if(fpg)CHECK(get32(baseline.param[2].data+12)==134217728U);
    CHECK(get32(original.param[2].data+12)==67243082U);
    spc|=fpc;spg|=fpg;
   }
   /* S2 Pro Primary: bit 8 loads its one factory stage (a bass shelf) as the unity stage; unity pregain always. */
   int s2p=profile==EQ_S2PRO_PRIMARY_PROFILE;
   if(s2p){
    if(flags&8)CHECK(baseline.param[3].size==40 && !memcmp(baseline.param[3].data,eq_factory_smini_primary_bypass_config,40));
    else CHECK(value_equal(&baseline.param[3],&original.param[3]));
    CHECK(original.param[3].size==40 && get32(original.param[2].data+12)==134217728U);
    spc|=(flags&8)!=0;
   }
   for(u32 k=0;k<3;k++)if(k!=2 || (!unity && !spg))CHECK(value_equal(&baseline.param[k],&original.param[k]));
   if(sp){
    if(spc)CHECK(baseline.param[3].size==40 && !memcmp(baseline.param[3].data,eq_factory_smini_primary_bypass_config,40));
    else CHECK(value_equal(&baseline.param[3],&original.param[3]) && original.param[3].size==104);
    const unsigned char *g=baseline.param[2].data;
    if(spg)CHECK(baseline.param[2].size==16 && get32(g)==1 && get32(g+4)==6 && !get32(g+8) && get32(g+12)==134217728U);
    CHECK(get32(original.param[2].data+12)==67243082U);
   }
   if(unity){
    const unsigned char *g=baseline.param[2].data;
    CHECK(baseline.param[2].size==16 && get32(g)==1 && get32(g+4)==6 && !get32(g+8) && get32(g+12)==134217728U);
    CHECK(get32(original.param[2].data+12)==67243082U && value_equal(&baseline.param[3],&original.param[3]));
   }
   /* The FIT Elite ULL stages have no factory stage; bit 8 does not touch them.
    * The ACE's ULL stages are bypassed like the EVO's, around the ACE's own shelf. */
   int bypass=eq_profile_is_ull(profile) && (profile<EQ_FITELITE_PROFILE_BASE || profile>=EQ_ACE_PROFILE_BASE) && (flags&8);
   if(bypass){
    const unsigned char *c=baseline.param[3].data;
    CHECK(baseline.param[3].size==76 && get32(c)==2);
    CHECK(get32(c+4)==6 && !get32(c+8) && !get16(c+12) && get16(c+14)==1);
    CHECK(get32(c+16)==1073741824U && get16(c+36)==2 && !get16(c+38));
    for(u32 k=20;k<36;k++)CHECK(!c[k]);
    CHECK(get32(c+40)==0xfffffff8U && get32(c+44)==0xffff0007U);
    CHECK(!memcmp(c+48,original.param[3].data+12,28));
    CHECK(!build_state(profile,&pilot,&expected));
   }else if(!unity && !spc && !spg)CHECK(state_equal(&baseline,&original));
   CHECK(run(1,&ten) && prewrite_blocked);
   CHECK(build_state(profile,&ten,&expected) && state_equal(&actual,&expected));
   /* The pregain is never written, with or without the flag. */
   CHECK(value_equal(&actual.param[2],&baseline.param[2]));
   if(unity){
    /* The user's stages are the ones built without the flag: no compensation is added. */
    struct eq_state plain;eq_factory_flags=flags&8;CHECK(build_state(profile,&ten,&plain));eq_factory_flags=flags;
    CHECK(value_equal(&actual.param[3],&plain.param[3]) && value_equal(&actual.param[1],&plain.param[1]) && !value_equal(&actual.param[2],&plain.param[2]));
   }
   struct eq_record *r=find_record(&snap.id,&snap.routes[0]);CHECK(r && r->reserved==flags);
   if(bypass){
    const unsigned char *c=actual.param[3].data;
    CHECK(actual.param[3].size==296 && get32(c)==2 && get16(c+14)==11);
    /* Stereo begins with our preamp, with no factory bass shelf ahead of it. */
    CHECK(get32(c+16)==(u32)dmg_eq_v2_auto_headroom_q30[29]);
    CHECK(get32(c+260)==0xfffffff8U && get32(c+264)==0xffff0007U);
    CHECK(!memcmp(c+268,original.param[3].data+12,28));
    for(u32 k=0;k<3;k++)CHECK(value_equal(&actual.param[k],&baseline.param[k]));
   }
   CHECK(run(1,&manual));sets=0;
   CHECK(run(2,&flat) && state_equal(&actual,&baseline) && !find_record(&snap.id,&snap.routes[0]));
   /* A failed SET remains owned and explicit OFF restores selected baseline. */
   reset(profile);fault=1;CHECK(!run(1,&ten) && sets==1);
   fault=0;CHECK(!run(1,&manual) && sets==1);CHECK(run(2,&flat) && state_equal(&actual,&baseline));
  }
 }
 for(u32 device=EQ_DEVICE_EVO0708;device<=EQ_DEVICE_DMG0708;device++){
  eq_device=device;u32 profile=device==EQ_DEVICE_EVO0708?1:7;
  eq_factory_flags=0;reset(profile);original=actual;
  eq_factory_flags=8;CHECK(!run(1,&ten) && !sets);
  reset(profile);eq_factory_flags=0;CHECK(!run(1,&ten) && !sets);
 }
 /* DMG Media: a live pregain that is not the selected calibration's is unknown; nothing is written. */
 eq_device=EQ_DEVICE_DMG0708;
 eq_factory_flags=0;reset(9);eq_factory_flags=16;CHECK(!run(1,&ten) && !sets);
 eq_factory_flags=16;reset(9);eq_factory_flags=0;CHECK(!run(1,&ten) && !sets);
 eq_factory_flags=16;reset(9);CHECK(run(1,&ten));{struct eq_record *m=find_record(&snap.id,&snap.routes[0]);CHECK(m && m->reserved==16);}
 eq_factory_flags=0;sets=gets=saves=0;CHECK(!run(2,&flat) && !sets && !strcmp(eq_error,"factory_profile_changed_reboot_required"));
 /* Even identical MSIIR bytes cannot cross a Media gain-generation change. */
 eq_device=EQ_DEVICE_EVO0708;eq_factory_flags=0;reset(3);CHECK(run(1,&ten));
 struct eq_record *r=find_record(&snap.id,&snap.routes[0]);CHECK(r && !r->reserved);
 eq_factory_flags=16;sets=gets=saves=0;
 CHECK(!run(2,&flat) && !sets && !gets && !saves);
 CHECK(!strcmp(eq_error,"factory_profile_changed_reboot_required"));
 snap.presence[0].state=4;
 CHECK(!journal_lifecycle(&snap,1,&remaining) && eq_journal_factory_mismatch && r->used && !saves);
 struct eq_spec source;struct eq_plan plan;u32 position;
 CHECK(!known_state(&snap.routes[0],&actual,r,&source,&plan,&position));
 struct eq_route alias=snap.routes[0];alias.session_id=126;alias.session=0x4000;alias.graph=0x5000;
 snap.routes[1]=alias;snap.count=2;CHECK(!alias_state(&snap,&alias,&actual,&source));
 /* Once reboot retires the graph, old ownership clears without any SET. */
 strcpy(snap.id.boot,"next-boot");
 CHECK(journal_lifecycle(&snap,1,&remaining) && !remaining && !r->used && !sets);
 eq_factory_flags=16;reset(3);CHECK(run(1,&ten));r=find_record(&snap.id,&snap.routes[0]);CHECK(r->reserved==16);
 eq_factory_flags=0;CHECK(!run(2,&flat));snap.presence[0].graph++;
 CHECK(journal_lifecycle(&snap,1,&remaining) && !remaining);
 puts("FACTORY_DSP_NATIVE_CHECKS_PASSED");return 0;
}
'''

JOURNAL_EXTRA = r'''
 /* V2 uses only known factory bits, without changing the released layout. */
 for(u32 flags=8;flags<=24;flags+=8){
  bad=good;bad.record[0]=imported.record[0];bad.record[0].reserved=flags;
  bad.crc=0;bad.crc=crc32(&bad,sizeof(bad));eq_directory=fd;
  CHECK(raw_save(&bad,0));eq_directory=-1;CHECK(journal_open(0));
  CHECK(eq_journal.record[0].reserved==flags);finish();
 }
 bad.record[0].reserved=1;bad.crc=0;bad.crc=crc32(&bad,sizeof(bad));eq_directory=fd;
 CHECK(raw_save(&bad,0));eq_directory=-1;CHECK(!journal_open(0));finish();
 legacy_fixture(&old);old.record[0].reserved=8;old.crc=0;old.crc=crc32(&old,sizeof(old));eq_directory=fd;
 CHECK(raw_save_bytes(&old,sizeof(old),0));eq_directory=-1;CHECK(!journal_open(0));finish();
'''


class FactoryDspNativeTests(unittest.TestCase):
    def run_harness(self, source, runtime=False):
        with tempfile.TemporaryDirectory(prefix='factory-dsp-native-') as directory:
            folder = Path(directory)
            c, binary = folder/'test.c', folder/'test'
            c.write_text(source)
            subprocess.run(['gcc', '-std=c11', '-O1', '-g', '-fsanitize=address,undefined',
                            '-fno-omit-frame-pointer', '-Wno-unused-function',
                            '-I', str(ROOT/'tools/native'), str(c), '-ldl', '-o', str(binary)], check=True)
            args = [str(binary)]
            if runtime:
                path = folder/'runtime'
                path.mkdir(mode=0o700)
                args.append(str(path))
            result = subprocess.run(args, capture_output=True, text=True, timeout=30)
            self.assertEqual(result.returncode, 0, result.stderr + result.stdout[-5000:])
            return result.stdout

    def test_hashes_stereo_baseline_restore_and_generation_changes(self):
        prefix = TRANSACTIONS.split('int main(void){', 1)[0]
        prefix = prefix.replace('#include "EQ_NATIVE_SOURCE"', DEVICE_MOCKS+'\n#include "EQ_NATIVE_SOURCE"')
        prefix = prefix.replace('dmg_eq_profiles[snap.routes[0].profile].miid',
                                'eq_profile(snap.routes[0].profile)->miid')
        source = (prefix+MAIN).replace('EQ_NATIVE_SOURCE', str(ROOT/'tools/native/system_eq.c'))
        self.assertIn('FACTORY_DSP_NATIVE_CHECKS_PASSED', self.run_harness(source))

    def test_factory_flags_journal_encoding_preserves_disk_layout(self):
        source = JOURNALS.replace(' CHECK(!unlinkat(fd,"journal.bin",0));CHECK(!fchmod(fd,0777));',
                                  JOURNAL_EXTRA+'\n CHECK(!unlinkat(fd,"journal.bin",0));CHECK(!fchmod(fd,0777));')
        source = source.replace('EQ_ENGINE_SOURCE', str(ROOT/'tools/native/eq_engine.h'))
        self.assertIn('ALL_JOURNAL_FILE_CHECKS_PASSED', self.run_harness(source, runtime=True))


if __name__ == '__main__':
    unittest.main()
