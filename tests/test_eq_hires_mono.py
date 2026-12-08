"""Hi-res and mono sources on the two Media stream types that open in their own shape.

direct PCM (PAL PCM_OFFLOAD, stream key 0xa100000f) and compressed offload (PAL
COMPRESSED, 0xa100000a) may carry 88.2/96/176.4/192 kHz or mono sources. Their
target filter sits behind a device-configured MFC that PAL sets to the speaker's
48 kHz stereo (tests/test_eq_rate_domain.py), so the helper accepts them there.
Every other stream type keeps 44.1/48 kHz stereo, and every other reject
(format such as DTS, topology, device key, device format, unknown graph) still
holds. Runs the real discovery and route tables of both devices against a
mocked HAL memory image; no device is touched. Static evidence only: no hi-res
or mono route has been read or heard on a device.
"""
import subprocess
import tempfile
import unittest
from pathlib import Path

import test_eq_discovery_review as review

ROOT = Path(__file__).resolve().parents[1]

HIRES = (88200, 96000, 176400, 192000)
NARROW = (44100, 48000)
REFUSED = (0, 8000, 11025, 16000, 22050, 32000, 44099, 64000, 96001, 128000, 352800, 384000, 0xffffffff)


def harness():
    text = review.HARNESS
    text = text.replace('#include "eq_discovery.h"', '#include "eq_engine.h"')
    start = text.index('static int route_profile(')
    text = text[:start] + text[text.index('#define CHECK', start):]
    text = text.replace('static unsigned char sk[24]', 'static unsigned char ak[16],ac[8],sk[24]')
    text = text.replace('{0x26000,aif2,sizeof(aif2)},', '{0x26000,aif2,sizeof(aif2)},{0x28000,ak,sizeof(ak)},{0x28100,ac,sizeof(ac)},')
    main = text.index('int main(void){')
    return text[:main] + MAIN


MAIN = r'''
/* A non-ULL speaker route: stream keys (type, instance), AIF keys device + devicepp, gain-dependent calibration key. */
static void media(u32 device,u32 stream,u32 instance,u32 rate,u32 channels){
 reset();eq_device=device;put32(sk+4,stream);put32(sk+12,instance);
 put32(ak,0xa2000000);put32(ak+4,0xa2000001);put32(ak+8,0xac000000);put32(ak+12,0xac000002);p64(aif+0x28,2);p64(aif+0x30,0x28000);
 put32(ac,0xd2000000);put32(ac+4,0);p64(aif+0x38,1);p64(aif+0x40,0x28100);
 put32(sess+0xb8,rate);put32(sess+0xbc,channels);
}
static int accepted(const char *name,u32 rate,u32 channels){
 struct eq_snapshot s;if(!discover(&s) || s.count!=1 || s.unknown_speakers)return 0;
 const struct dmg_eq_profile *p=eq_profile(s.routes[0].profile);
 return p && !strcmp(p->name,name) && s.routes[0].media[0]==rate && s.routes[0].media[1]==channels && eq_profile_group(s.routes[0].profile)==EQ_GROUP_MEDIA;
}
static int rejected(u32 reasons){struct eq_snapshot s;return discover(&s) && !s.count && s.unknown_speakers==1 && s.rejected[0].reasons==reasons;}
static int rejected_with(u32 reason){struct eq_snapshot s;return discover(&s) && !s.count && s.unknown_speakers==1 && (s.rejected[0].reasons&reason);}
#define CHECK(x) do{if(!(x)){fprintf(stderr,"hires check failed line %d device %u stream %x rate %u\n",__LINE__,dev,stream,rate);return __LINE__;}}while(0)
int main(void){
 static const u32 hires[]={88200,96000,176400,192000},narrow[]={44100,48000};
 static const u32 refused[]={0,8000,11025,16000,22050,32000,44099,64000,96001,128000,352800,384000,0xffffffffU};
 static const u32 own[]={0xa100000fU,0xa100000aU};
 u32 dev=0,stream=0,rate=0;
 for(u32 d=0;d<2;d++){
  dev=d?EQ_DEVICE_DMG0708:EQ_DEVICE_EVO0708;
  for(u32 i=0;i<2;i++){stream=own[i];
   /* EVO: direct PCM is media_shared, compressed is media_offload. DMG: one media_shared. */
   const char *name=d || stream==0xa100000fU?"media_shared":"media_offload";
   for(u32 j=0;j<6;j++){rate=j<2?narrow[j]:hires[j-2];
    for(u32 ch=1;ch<=2;ch++){media(dev,stream,1,rate,ch);CHECK(accepted(name,rate,ch));}}
   for(u32 j=0;j<sizeof(refused)/sizeof(refused[0]);j++){rate=refused[j];media(dev,stream,1,rate,2);CHECK(rejected(EQ_REJECT_RATE));}
   rate=96000;
   { static const u32 channels[]={0,3,4,6,8};for(u32 c=0;c<5;c++){media(dev,stream,1,96000,channels[c]);CHECK(rejected(EQ_REJECT_CHANNELS));} }
   /* The other gates hold for a hi-res mono source on these streams. */
   media(dev,stream,1,96000,1);put32(sess+0xc0,14);CHECK(rejected(EQ_REJECT_FORMAT)); /* speech codec / DTS range */
   media(dev,stream,1,96000,1);put32(sess+0xc0,1);CHECK(rejected(EQ_REJECT_FORMAT)); /* 8-bit */
   media(dev,stream,1,96000,1);put32(device+0xa8,96000);CHECK(rejected(EQ_REJECT_DEVICE_MEDIA));
   media(dev,stream,1,96000,1);put32(device+0xac,1);CHECK(rejected(EQ_REJECT_DEVICE_MEDIA));
   media(dev,stream,1,96000,1);put32(sess+0x74,1);CHECK(rejected(EQ_REJECT_MODE));
   media(dev,stream,1,96000,1);memcpy(aif2,aif,sizeof(aif));p64(aif,0x26000);p64(aif2+8,0x23000);p64(sess+0x50,0x26000);CHECK(rejected_with(EQ_REJECT_TOPOLOGY));
   /* Another device key (headphones, for example) is not a speaker route: left alone, not even listed. */
   media(dev,stream,1,96000,1);put32(dk+4,0xa2000002);put32(ak+4,0xa2000002);{struct eq_snapshot s;CHECK(discover(&s) && !s.count && !s.unknown_speakers);}
   media(dev,stream,1,96000,1);put32(aif+0x10,8);CHECK(rejected(EQ_REJECT_DEVICE)); /* another backend */
   media(dev,stream,1,96000,1);put32(dc+4,3);CHECK(rejected(EQ_REJECT_DEVICE));
   media(dev,stream,1,96000,1);put32(ak+12,0xac00000b);CHECK(rejected_with(EQ_REJECT_GRAPH)); /* mspp devicepp */
   media(dev,stream,2,96000,1);CHECK(rejected(EQ_REJECT_GRAPH|EQ_REJECT_RATE|EQ_REJECT_CHANNELS)); /* no instance 2 graph */
  }
  /* Streams that open at 48 kHz stereo by policy keep the narrow rule, on every profile they map to. */
  { static const u32 narrow_streams[][2]={{0xa1000001U,1},{0xa1000001U,2},{0xa100000eU,1},{0xa100000eU,2},{0xa1000018U,1}};
    for(u32 k=0;k<5;k++){stream=narrow_streams[k][0];
     for(u32 j=0;j<4;j++){rate=hires[j];media(dev,stream,narrow_streams[k][1],rate,2);CHECK(rejected(EQ_REJECT_RATE));}
     rate=48000;media(dev,stream,narrow_streams[k][1],48000,1);CHECK(rejected(EQ_REJECT_CHANNELS));
     media(dev,stream,narrow_streams[k][1],48000,2);{struct eq_snapshot s;CHECK(discover(&s) && s.count==1);} } }
  /* An unrecognised stream type (VoIP RX) gets no hi-res or mono allowance. */
  stream=0xa1000005U;rate=96000;media(dev,stream,1,96000,1);CHECK(rejected(EQ_REJECT_GRAPH|EQ_REJECT_RATE|EQ_REJECT_CHANNELS));
  rate=48000;media(dev,stream,1,48000,2);CHECK(rejected(EQ_REJECT_GRAPH));
 }
 /* The monitor names the stream type of accepted and rejected routes. */
 if(strcmp(stream_name(0xa100000fU),"direct_pcm") || strcmp(stream_name(0xa100000aU),"compressed_offload") || strcmp(stream_name(0xa1000001U),"deep_buffer")
    || strcmp(stream_name(0xa1000005U),"other") || strcmp(stream_name(0),"none"))return 900;
 media(EQ_DEVICE_DMG0708,0xa100000fU,1,32000,1);{struct eq_snapshot s;if(!discover(&s) || s.rejected[0].stream!=0xa100000fU)return 901;}
 puts("HIRES_MONO_CHECKS_PASSED");return 0;
}
'''


class HiresMonoDiscoveryTests(unittest.TestCase):
    def test_accepted_set_and_remaining_rejects(self):
        with tempfile.TemporaryDirectory(prefix='eq-hires-') as tmp:
            cfile, executable = Path(tmp) / 'check.c', Path(tmp) / 'check'
            cfile.write_text(harness())
            build = subprocess.run(['gcc', '-std=c11', '-O1', '-g', '-fsanitize=address,undefined',
                                    '-fno-omit-frame-pointer', '-Wno-unused-function', '-I',
                                    str(ROOT / 'tools/native'), str(cfile), '-ldl', '-o', str(executable)],
                                   capture_output=True, text=True)
            self.assertEqual(build.returncode, 0, build.stderr[-4000:])
            result = subprocess.run([str(executable)], capture_output=True, text=True, timeout=30)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertEqual(result.stderr, '')
            self.assertTrue(result.stdout.endswith('HIRES_MONO_CHECKS_PASSED\n'))

    def test_accepted_rates_are_rates_the_direct_pcm_policy_offers(self):
        # The stock policy lets direct_pcm open at 8 to 384 kHz; the helper accepts six of them.
        import json
        paths = json.loads((ROOT / 'diagnostics/precision-test/android-output-path-map.json').read_text())
        direct, = [p for p in paths['policy_output_profiles'] if p['name'] == 'direct_pcm']
        policy = {int(r) for r in direct['sample_rates']}
        self.assertLessEqual(set(HIRES) | set(NARROW), policy)
        self.assertTrue({r for r in REFUSED if r} & policy)


if __name__ == '__main__':
    unittest.main()
