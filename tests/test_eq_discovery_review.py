"""Independent host-only fault tests for bounded AGM metadata discovery."""
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

HARNESS = r'''
#define _GNU_SOURCE
#define DMG_EQ_HOST_TEST
#include "eq_platform.h"
static int mock_read_file(const char *,void *,size_t);
static int mock_property(const char *,char *);
static int mock_open(const char *,int,...);
static int mock_close(int);
static ssize_t mock_pread(int,void *,size_t,long);
#define read_file mock_read_file
#define __system_property_get mock_property
#define open mock_open
#define close mock_close
#define pread mock_pread
#include "eq_discovery.h"
#undef read_file
#undef __system_property_get
#undef open
#undef close
#undef pread

static unsigned char pool[16],sess[264],graph[224],aif[104],device[248];
static unsigned char sk[24],sc[8],dk[8],dc[8],aif2[104],sess2[264];
static unsigned char poolptr[8];
static int fault,boot_reads,maps_reads,sk_reads,memory_calls;
static void p64(unsigned char *b,u64 v){for(int i=0;i<8;i++)b[i]=(unsigned char)(v>>(i*8));}
static void reset(void){
 memset(pool,0,sizeof(pool));memset(sess,0,sizeof(sess));memset(graph,0,sizeof(graph));
 memset(aif,0,sizeof(aif));memset(device,0,sizeof(device));memset(sk,0,sizeof(sk));
 memset(sc,0,sizeof(sc));memset(dk,0,sizeof(dk));memset(dc,0,sizeof(dc));
 memset(aif2,0,sizeof(aif2));memset(sess2,0,sizeof(sess2));
 fault=boot_reads=maps_reads=sk_reads=memory_calls=0;
 p64(poolptr,0x20000);p64(pool,0x21000);p64(pool+8,0x21000);
 p64(sess,0x20000);p64(sess+8,0x20000);put32(sess+0x10,125);put32(sess+0x14,3);
 p64(sess+0x18,2);p64(sess+0x20,0x25000);p64(sess+0x28,1);p64(sess+0x30,0x25100);
 p64(sess+0x48,0x23000);p64(sess+0x50,0x23000);p64(sess+0x68,0x22000);put32(sess+0x70,1);
 put32(sess+0xb8,48000);put32(sess+0xbc,2);put32(sess+0xc0,5);
 put32(sk,0xa1000000);put32(sk+4,0xa1000011);put32(sk+8,0xab000000);put32(sk+12,1);
 put32(sc,0xa4000000);put32(sc+4,8);
 put32(graph+0x8c,0x100);p64(graph+0x90,0x147534c);p64(graph+0xd8,0x21000);
 p64(aif,0x21048);p64(aif+8,0x21048);put32(aif+0x10,7);p64(aif+0x18,0x24000);put32(aif+0x20,6);
 strcpy((char *)device,"CODEC_DMA-LPAIF_WSA-RX-0");put32(device+0xa8,48000);put32(device+0xac,2);put32(device+0xb0,3);put32(device+0xb4,1);
 p64(device+0xb8,1);p64(device+0xc0,0x25200);p64(device+0xc8,1);p64(device+0xd0,0x25300);put32(device+0xf4,3);
 put32(dk,0xa2000000);put32(dk+4,0xa2000001);put32(dc,0xa9000000);put32(dc+4,2);
}
static int mock_read_file(const char *path,void *out,size_t cap){
 const char *s=0;
 if(!strcmp(path,"/proc/sys/kernel/random/boot_id")){boot_reads++;s=fault==22 && boot_reads>1?"aa443430-ac58-4239-896e-e239e738a00c\n":"ba443430-ac58-4239-896e-e239e738a00c\n";}
 else if(!strcmp(path,"/proc/1222/cmdline"))s="/vendor/bin/hw/android.hardware.audio.service_64";
 else if(!strcmp(path,"/proc/1222/stat"))s="1222 (audio service) R 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 1005 0\n";
 else if(!strcmp(path,"/proc/1222/maps")){
  maps_reads++;s=fault==23 && maps_reads>1?
  "00010000-00030000 rw-p 00000000 00:00 0 [anon]\n00101000-00141000 r-xp 00000000 00:01 1 /vendor/lib64/libagm.so\n":
  "00010000-00030000 rw-p 00000000 00:00 0 [anon]\n00100000-00140000 r-xp 00000000 00:01 1 /vendor/lib64/libagm.so\n";
 }
 if(!s)return -1;size_t n=strlen(s);if(n>cap)n=cap;memcpy(out,s,n);return (int)n;
}
static int mock_property(const char *name,char *out){
 const char *s=!strcmp(name,"init.svc_debug_pid.vendor.audio-hal")?"1222":"running";
 if(fault==24)s="wrong";strcpy(out,s);return (int)strlen(s);
}
/* property_is was defined before the macro indirection. */
int __system_property_get(const char *name,char *out){return mock_property(name,out);}
static int mock_open(const char *name,int flags,...){(void)flags;return !strcmp(name,"/proc/1222/mem")?77:-1;}
static int mock_close(int fd){return fd==77?0:-1;}
struct block {u64 at;unsigned char *p;size_t n;};
static ssize_t mock_pread(int fd,void *out,size_t n,long off){
 memory_calls++;if(fd!=77)return -1;
 struct block blocks[]={
 {0x12ac88,poolptr,sizeof(poolptr)},{0x20000,pool,sizeof(pool)},
 {0x21000,sess,sizeof(sess)},{0x22000,graph,sizeof(graph)},
 {0x23000,aif,sizeof(aif)},{0x24000,device,sizeof(device)},
 {0x25000,sk,sizeof(sk)},{0x25100,sc,sizeof(sc)},{0x25200,dk,sizeof(dk)},{0x25300,dc,sizeof(dc)},
 {0x26000,aif2,sizeof(aif2)},{0x27000,sess2,sizeof(sess2)}};
 for(size_t i=0;i<sizeof(blocks)/sizeof(blocks[0]);i++)if((u64)off>=blocks[i].at && (u64)off-blocks[i].at<=blocks[i].n && n<=blocks[i].n-((u64)off-blocks[i].at)){
  if(fault==21 && (u64)off==0x25000 && ++sk_reads>1)sk[4]^=1;
  memcpy(out,blocks[i].p+((u64)off-blocks[i].at),n);return fault==25?(ssize_t)n-1:(ssize_t)n;
 }return -1;
}
static int route_profile(const struct eq_keys *keys){
 return keys->n==3 && key_equals(keys,0xa1000000,0xa1000011) && key_equals(keys,0xab000000,1) && key_equals(keys,0xa2000000,0xa2000001)?1:-1;
}
#define CHECK(x) do{if(!(x)){fprintf(stderr,"independent discovery check failed line%d\n",__LINE__);return __LINE__;}}while(0)
int main(void){
 struct eq_snapshot good,snap;
 reset();CHECK(discover(&good) && good.count==1 && !good.unknown_speakers);
 CHECK(good.routes[0].session_id==125 && good.routes[0].profile==1 && good.id.pool==0x20000);
 CHECK(route_guard(&good.id,&good.routes[0],1));
 reset();p64(pool,0xaa00000000021000UL);p64(pool+8,0xbb00000000021000UL);CHECK(discover(&snap) && snap.count==1);
 reset();p64(sess,0x21000);CHECK(!discover(&snap)); /* cyclic list */
 reset();p64(sess+8,0x21000);CHECK(!discover(&snap)); /* broken backlink */
 reset();p64(pool+8,0x22000);CHECK(!discover(&snap)); /* tail mismatch */
 reset();p64(sess+0x18,33);CHECK(!discover(&snap)); /* key cap */
 reset();put32(sk+8,0xa1000000);CHECK(!discover(&snap)); /* one key with two values */
 /* A pair the HAL repeats when it reconnects a stream counts once; the same key with another value does not. */
 reset();p64(sess+0x18,3);memcpy(sk+16,sk,8);CHECK(discover(&snap) && snap.count==1 && snap.routes[0].sgkv.n==2 && same_incarnation(&good.id,&good.routes[0],&snap.id,&snap.routes[0]));
 reset();p64(sess+0x18,3);memcpy(sk+16,sk,8);put32(sk+20,7);CHECK(!discover(&snap));
 reset();p64(sess+0x68,0x40000);CHECK(!discover(&snap)); /* outside map */
 reset();p64(graph+0xd8,0x27000);CHECK(!discover(&snap)); /* wrong graph backref */
 reset();put32(sess+0x14,5);CHECK(!discover(&snap)); /* unknown ABI state */
 reset();put32(aif+0x20,7);CHECK(!discover(&snap)); /* unknown AIF state */
 reset();put32(device+0xf4,0);CHECK(!discover(&snap)); /* inactive device */
 reset();put32(sk+4,0xdeadbeef);CHECK(discover(&snap) && snap.count==0 && snap.unknown_speakers==1);
 /* The EQ stage runs at the 48 kHz device rate after the device MFC, so a
  * 44.1 kHz stream is the same supported route with the same journal ABI. */
 reset();put32(sess+0xb8,44100);CHECK(discover(&snap) && snap.count==1 && !snap.unknown_speakers);
 CHECK(snap.routes[0].session_id==125 && snap.routes[0].profile==good.routes[0].profile && snap.routes[0].media[0]==44100 && snap.routes[0].device_media[0]==48000);
 /* The observed stock music route: 44.1 kHz S16 stream on a 16-bit device. */
 reset();put32(sess+0xb8,44100);put32(sess+0xc0,2);put32(device+0xb0,2);CHECK(discover(&snap) && snap.count==1 && !snap.unknown_speakers);
 { static const u32 rates[]={0,8000,16000,22050,32000,44099,44101,47999,48001,88200,96000,176400,192000,0xffffffffU};
   for(u32 i=0;i<sizeof(rates)/sizeof(rates[0]);i++){reset();put32(sess+0xb8,rates[i]);CHECK(discover(&snap) && !snap.count && snap.unknown_speakers==1);
    CHECK(snap.rejected[0].session_id==125 && snap.rejected[0].reasons==EQ_REJECT_RATE && snap.rejected[0].media[0]==rates[i] && snap.rejected[0].device_media[0]==48000);} }
 /* Source formats: PCM S16..S32 and music decoders MP3..Vorbis only. */
 for(u32 format=2;format<=13;format++){reset();put32(sess+0xc0,format);CHECK(discover(&snap) && snap.count==1 && !snap.unknown_speakers && snap.routes[0].media[2]==format);}
 { static const u32 formats[]={0,1,14,15,16,17,18,19,20,0x100,0xffffffffU};
   for(u32 i=0;i<sizeof(formats)/sizeof(formats[0]);i++){reset();put32(sess+0xc0,formats[i]);CHECK(discover(&snap) && !snap.count && snap.unknown_speakers==1 && snap.rejected[0].reasons==EQ_REJECT_FORMAT && snap.rejected[0].media[2]==formats[i]);} }
 /* Device: exactly 48 kHz stereo PCM S16..S32. A compressed or 44.1 kHz
  * speaker backend would invalidate the 48 kHz filter design. */
 for(u32 format=2;format<=5;format++){reset();put32(device+0xb0,format);CHECK(discover(&snap) && snap.count==1 && !snap.unknown_speakers && snap.routes[0].device_media[2]==format);}
 { static const u32 formats[]={0,1,6,7,13,14,0xffffffffU};
   for(u32 i=0;i<sizeof(formats)/sizeof(formats[0]);i++){reset();put32(device+0xb0,formats[i]);CHECK(discover(&snap) && !snap.count && snap.unknown_speakers==1 && snap.rejected[0].reasons==EQ_REJECT_DEVICE_MEDIA);} }
 { static const u32 rates[]={0,44100,96000,47999,48001};
   for(u32 i=0;i<sizeof(rates)/sizeof(rates[0]);i++){reset();put32(device+0xa8,rates[i]);CHECK(discover(&snap) && !snap.count && snap.unknown_speakers==1 && snap.rejected[0].reasons==EQ_REJECT_DEVICE_MEDIA && snap.rejected[0].device_media[0]==rates[i]);} }
 reset();put32(sess+0xb8,44100);put32(device+0xa8,44100);CHECK(discover(&snap) && !snap.count && snap.unknown_speakers==1 && snap.rejected[0].reasons==EQ_REJECT_DEVICE_MEDIA);
 reset();put32(device+0xac,1);CHECK(discover(&snap) && !snap.count && snap.unknown_speakers==1 && snap.rejected[0].reasons==EQ_REJECT_DEVICE_MEDIA);
 reset();put32(sess+0xb8,96000);put32(device+0xb0,1);CHECK(discover(&snap) && !snap.count && snap.unknown_speakers==1 && snap.rejected[0].reasons==(EQ_REJECT_RATE|EQ_REJECT_DEVICE_MEDIA));
 reset();put32(sess+0xbc,1);CHECK(discover(&snap) && !snap.count && snap.unknown_speakers==1 && snap.rejected[0].reasons==EQ_REJECT_CHANNELS);
 reset();put32(sess+0xc0,1);CHECK(discover(&snap) && !snap.count && snap.unknown_speakers==1); /* S8 excluded */
 /* Data formats. PCM keeps the released rule: only the unset value. Music
  * decoders may also report generic (5) or raw (6) compressed. The speaker
  * device must be fixed point (1). */
 for(u32 data=1;data<=9;data++){reset();put32(sess+0xc4,data);CHECK(discover(&snap) && !snap.count && snap.unknown_speakers==1 && snap.rejected[0].reasons==EQ_REJECT_FORMAT && snap.rejected[0].media[3]==data);}
 for(u32 data=0;data<=9;data++){reset();put32(sess+0xc0,7);put32(sess+0xc4,data);int ok=data==0 || data==5 || data==6;
  CHECK(discover(&snap) && snap.count==(u32)ok && snap.unknown_speakers==(u32)!ok);if(!ok)CHECK(snap.rejected[0].reasons==EQ_REJECT_FORMAT);}
 reset();put32(sess+0xc0,14);put32(sess+0xc4,6);CHECK(discover(&snap) && !snap.count && snap.unknown_speakers==1 && snap.rejected[0].reasons==EQ_REJECT_FORMAT);
 { static const u32 data[]={0,2,3,5,6,0xffffffffU};
   for(u32 i=0;i<sizeof(data)/sizeof(data[0]);i++){reset();put32(device+0xb4,data[i]);CHECK(discover(&snap) && !snap.count && snap.unknown_speakers==1 && snap.rejected[0].reasons==EQ_REJECT_DEVICE_MEDIA && snap.rejected[0].device_media[3]==data[i]);} }
 reset();put32(sess+0x14,0);CHECK(discover(&snap) && !snap.count && !snap.unknown_speakers);
 reset();memcpy(aif2,aif,sizeof(aif));p64(aif,0x26000);p64(aif2+8,0x23000);p64(sess+0x50,0x26000);CHECK(discover(&snap) && !snap.count && snap.unknown_speakers==1);
 /* 0.12.14 (his word 2026-12-27): an output the stream has left stays listed, closed (state 0), after Android
  * moved the stream. It is not counted, whichever place it has in the list. Every other state still is. */
 reset();memcpy(aif2,aif,sizeof(aif));p64(aif,0x26000);p64(aif2+8,0x23000);p64(sess+0x50,0x26000);put32(aif2+0x20,0);
 CHECK(discover(&snap) && snap.count==1 && !snap.unknown_speakers && snap.routes[0].aif==0x23000);
 reset();memcpy(aif2,aif,sizeof(aif));p64(aif,0x26000);p64(aif2+8,0x23000);p64(sess+0x50,0x26000);put32(aif+0x20,0);
 CHECK(discover(&snap) && snap.count==1 && !snap.unknown_speakers && snap.routes[0].aif==0x26000);
 for(u32 state=1;state<=6;state++){reset();memcpy(aif2,aif,sizeof(aif));p64(aif,0x26000);p64(aif2+8,0x23000);p64(sess+0x50,0x26000);put32(aif2+0x20,state);
  CHECK(discover(&snap) && !snap.count && snap.unknown_speakers==1 && (snap.rejected[0].reasons&EQ_REJECT_TOPOLOGY));}
 reset();memcpy(aif2,aif,sizeof(aif));p64(aif,0x26000);p64(aif2+8,0x23000);p64(sess+0x50,0x26000);put32(aif2+0x20,7);CHECK(!discover(&snap));
 /* Only closed outputs listed: nothing is playing through the stream, as before. */
 reset();put32(aif+0x20,0);CHECK(discover(&snap) && !snap.count);
 reset();memcpy(sess2,sess,sizeof(sess));p64(sess,0x27000);p64(sess2+8,0x21000);p64(pool+8,0x27000);CHECK(!discover(&snap)); /* duplicate sessionID */
 reset();p64(aif+0x28,2);p64(aif+0x30,0x25000);CHECK(discover(&snap) && !snap.count && snap.unknown_speakers==1); /* ULL disallows AIFkeys */
 reset();fault=21;CHECK(!discover(&snap));
 reset();fault=22;CHECK(!discover(&snap));
 reset();fault=23;CHECK(!discover(&snap));
 reset();fault=24;CHECK(!discover(&snap));
 reset();fault=25;CHECK(!discover(&snap));
 reset();p64(sess+0xf8,0x1234);CHECK(!route_guard(&good.id,&good.routes[0],1));
 reset();put32(sc+4,9);CHECK(discover(&snap) && same_incarnation(&good.id,&good.routes[0],&snap.id,&snap.routes[0]));CHECK(!route_guard(&good.id,&good.routes[0],0));
 /* Exact volume: PAL leaves the level key out of the stream's calibration keys on the
  * stream types listed in <config_volume>. Only direct PCM, compressed offload and ULL
  * may have none; every other stream type, and any other key, is still rejected. */
 reset();p64(sess+0x28,0);CHECK(discover(&snap) && snap.count==1 && !snap.unknown_speakers && snap.routes[0].sckv.n==0);
 { static const u32 streams[]={0xa100000f,0xa100000a};
   for(u32 i=0;i<2;i++){reset();p64(sess+0x28,0);put32(sk+4,streams[i]);CHECK(discover(&snap) && !snap.count && snap.unknown_speakers==1 && !(snap.rejected[0].reasons&EQ_REJECT_CALIBRATION));} }
 { static const u32 streams[]={0xa1000001,0xa100000e,0xa1000018,0xa1000005,0xdeadbeef};
   for(u32 i=0;i<5;i++){reset();p64(sess+0x28,0);put32(sk+4,streams[i]);CHECK(discover(&snap) && !snap.count && snap.unknown_speakers==1 && (snap.rejected[0].reasons&EQ_REJECT_CALIBRATION));} }
 reset();put32(sc,0xa5000000);CHECK(discover(&snap) && !snap.count && snap.unknown_speakers==1 && snap.rejected[0].reasons==EQ_REJECT_CALIBRATION);
 puts("INDEPENDENT_DISCOVERY_CHECKS_PASSED");return 0;
}
'''


class EqDiscoveryReviewTests(unittest.TestCase):
    def test_bounded_discovery_and_identity_faults(self):
        with tempfile.TemporaryDirectory(prefix="eq-discovery-review-") as tmp:
            cfile, executable = Path(tmp) / "check.c", Path(tmp) / "check"
            cfile.write_text(HARNESS)
            result = subprocess.run(
                ["gcc", "-std=c11", "-O1", "-g", "-fsanitize=address,undefined",
                 "-fno-omit-frame-pointer", "-Wno-unused-function", "-I", str(ROOT / "tools/native"),
                 str(cfile), "-ldl", "-o", str(executable)],
                capture_output=True, text=True,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            result = subprocess.run([str(executable)], capture_output=True, text=True, timeout=15)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertEqual(result.stderr, "")
            self.assertTrue(result.stdout.endswith("INDEPENDENT_DISCOVERY_CHECKS_PASSED\n"))


if __name__ == "__main__":
    unittest.main()
