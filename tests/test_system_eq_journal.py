"""Exercise native journal files in a host temporary directory, never on device."""
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
HARNESS = r'''
#define _GNU_SOURCE
#include <stdio.h>
#include <stdlib.h>
#include <stdint.h>
#include <string.h>
#include <unistd.h>
#include <fcntl.h>
#include <sys/stat.h>
#include <sys/file.h>
#include <errno.h>
#include <stdarg.h>
static char runtime[512];
static int wrong_owner,short_reads;
static int host_open(const char *p,int flags,...){
 mode_t mode=0;if(flags&O_CREAT){va_list a;va_start(a,flags);mode=va_arg(a,int);va_end(a);}
 if(!strcmp(p,"/data/adb/dmg_audio_fix/system-eq"))p=runtime;return open(p,flags,mode);
}
static int host_fstat(int fd,struct stat *s){int rc=fstat(fd,s);if(!rc)s->st_uid=wrong_owner?1000:0;return rc;}
static ssize_t host_read(int fd,void *b,size_t n){if(short_reads && n>7)n=7;return read(fd,b,n);}
#define DMG_EQ_HOST_TEST
#define open host_open
#define fstat host_fstat
#define read host_read
#include "EQ_ENGINE_SOURCE"
#undef open
#undef fstat
#undef read
static void finish(void){if(eq_directory>=0)close(eq_directory);eq_directory=-1;}
static int raw_save_bytes(const void *j,size_t bytes,int extra){int fd=openat(eq_directory,"journal.bin",O_WRONLY|O_CREAT|O_TRUNC|O_NOFOLLOW,0600);if(fd<0)return 0;int ok=write(fd,j,bytes)==(ssize_t)bytes;if(extra)ok&=write(fd,"x",1)==1;close(fd);return ok;}
static int raw_save(const struct eq_journal *j,int extra){return raw_save_bytes(j,sizeof(*j),extra);}
static void legacy_fixture(struct eq_journal_v1 *j){
 memset(j,0,sizeof(*j));j->magic=0x45514a32;j->version=1;j->bytes=sizeof(*j);
 for(u32 i=0;i<8;i++){
  struct eq_record_v1 *r=&j->record[i];r->used=1;r->id.pid=100;r->id.ticks=200;strcpy(r->id.boot,"legacy-boot");r->route.session_id=100+i;r->route.session=0x1000+i;r->route.graph=0x2000+i;r->route.handle=0x3000+i;r->route.profile=i?0:1;
  r->target.kind=1;r->target.gain[0]=4;r->target.gain[1]=4;r->target.gain[2]=r->target.gain[3]=r->target.gain[4]=-2;
  if(i==0)r->source=r->target;else {r->pending=1;r->blocked=1;if(i>=4){r->restore_pending=1;r->restore_from_step=i-4;}}
 }
 j->crc=crc32(j,sizeof(*j));
}
#define CHECK(x) do{if(!(x)){fprintf(stderr,"FAILED line %d: %s\n",__LINE__,#x);return __LINE__;}}while(0)
int main(int argc,char **argv){
 if(argc!=2)return 2;strcpy(runtime,argv[1]);short_reads=1;
 CHECK(journal_open(1));CHECK(journal_save());struct eq_journal good=eq_journal;finish();
 CHECK(journal_open(0));CHECK(!memcmp(&eq_journal,&good,sizeof(good)));finish();
 /* Byte corruption, truncation and extra data cannot be read as ownership. */
 CHECK(journal_open(1));struct eq_journal bad=good;bad.magic^=1;CHECK(raw_save(&bad,0));finish();CHECK(!journal_open(0));finish();
 int fd=open(runtime,O_DIRECTORY|O_RDONLY);CHECK(fd>=0);int f=openat(fd,"journal.bin",O_WRONLY|O_TRUNC);CHECK(f>=0);CHECK(write(f,"bad",3)==3);close(f);CHECK(!journal_open(0));finish();
 eq_directory=fd;CHECK(raw_save(&good,1));eq_directory=-1;CHECK(!journal_open(0));finish();
 eq_directory=fd;CHECK(raw_save(&good,0));eq_directory=-1;
 /* The stat wrapper simulates root ownership but preserves real modes/types. */
 f=openat(fd,"journal.bin",O_RDONLY);CHECK(f>=0);CHECK(!fchmod(f,0644));close(f);CHECK(!journal_open(0));finish();
 f=openat(fd,"journal.bin",O_RDONLY);CHECK(f>=0);CHECK(!fchmod(f,0600));close(f);wrong_owner=1;CHECK(!journal_open(0));finish();wrong_owner=0;
 CHECK(!linkat(fd,"journal.bin",fd,"other",0));CHECK(!journal_open(0));finish();CHECK(!unlinkat(fd,"other",0));
 CHECK(!renameat(fd,"journal.bin",fd,"other"));CHECK(!symlinkat("other",fd,"journal.bin"));CHECK(!journal_open(0));finish();CHECK(!unlinkat(fd,"journal.bin",0));CHECK(!unlinkat(fd,"other",0));
 CHECK(!symlinkat("missing",fd,"journal.bin"));CHECK(!journal_open(0));finish();CHECK(!unlinkat(fd,"journal.bin",0));
 /* A valid CRC cannot authorize an out-of-range slider or duplicated owner. */
 bad=good;bad.record[0].used=1;bad.record[0].source.kind=1;bad.record[0].source.gain[0]=7;bad.crc=0;bad.crc=crc32(&bad,sizeof(bad));eq_directory=fd;CHECK(raw_save(&bad,0));eq_directory=-1;CHECK(!journal_open(0));finish();
 bad=good;bad.record[0].used=bad.record[1].used=1;bad.crc=0;bad.crc=crc32(&bad,sizeof(bad));eq_directory=fd;CHECK(raw_save(&bad,0));eq_directory=-1;CHECK(!journal_open(0));finish();
 /* Exact v1 ABI survives read-only upgrade: active, paused and pending graphs
  * retain their original five-band response and restore checkpoints. */
 struct eq_journal_v1 old;legacy_fixture(&old);eq_directory=fd;CHECK(raw_save_bytes(&old,sizeof(old),0));eq_directory=-1;
 CHECK(journal_open(0) && eq_journal.version==2 && eq_journal.bytes==sizeof(eq_journal));struct eq_journal imported=eq_journal;finish();
 struct eq_journal_v1 disk_old;f=openat(fd,"journal.bin",O_RDONLY);CHECK(f>=0 && read(f,&disk_old,sizeof(disk_old))==sizeof(disk_old));close(f);CHECK(!memcmp(&old,&disk_old,sizeof(old)));
 for(u32 i=0;i<8;i++){
  const struct eq_record_v1 *a=&old.record[i];struct eq_record *b=&imported.record[i];CHECK(b->used==a->used && b->pending==a->pending && b->blocked==a->blocked && b->restore_pending==a->restore_pending && b->restore_from_step==a->restore_from_step);CHECK(!memcmp(&b->id,&a->id,sizeof(a->id)) && !memcmp(&b->route,&a->route,sizeof(a->route)));
  CHECK(b->target.kind==1 && b->target.gain[0]==4 && b->target.gain[1]==4 && b->target.gain[4]==-2 && !b->target.headroom_mode && !b->target.preamp_half_db);for(u32 k=5;k<10;k++)CHECK(!b->source.gain[k] && !b->target.gain[k]);
  struct eq_state from,to;struct eq_plan plan,known;struct eq_spec source;u32 position;CHECK(build_state(b->route.profile,&b->source,&from) && build_state(b->route.profile,&b->target,&to));CHECK(make_plan(&from,&to,0,&plan));
  if(!i)CHECK(known_state(&b->route,&to,b,&source,&known,&position)==1 && source.kind==1);
  else if(i<4)CHECK(known_state(&b->route,&plan.state[i],b,&source,&known,&position)>0);
  else CHECK(known_state(&b->route,&plan.state[b->restore_from_step],b,&source,&known,&position)>0);
  struct eq_snapshot snapshot={0};snapshot.id=b->id;snapshot.presence_count=1;snapshot.presence[0]=(struct eq_presence){b->route.session_id,4,1,0,b->route.session,b->route.graph};CHECK(record_alive(b,&snapshot));
 }
 CHECK(journal_open(1));CHECK(journal_save());struct eq_journal migrated=eq_journal;finish();CHECK(journal_open(0) && !memcmp(&eq_journal,&migrated,sizeof(migrated)));finish();
 /* An old-file version cannot smuggle a v2 kind through its shorter schema. */
 legacy_fixture(&old);old.record[0].target.kind=4;old.crc=0;old.crc=crc32(&old,sizeof(old));eq_directory=fd;CHECK(raw_save_bytes(&old,sizeof(old),0));eq_directory=-1;CHECK(!journal_open(0));finish();
 legacy_fixture(&old);old.record[0].target.gain[4]=7;old.crc=0;old.crc=crc32(&old,sizeof(old));eq_directory=fd;CHECK(raw_save_bytes(&old,sizeof(old),0));eq_directory=-1;CHECK(!journal_open(0));finish();
 /* V2 manual/auto specs round-trip, while invalid half-steps cannot own DSP. */
 bad=good;bad.record[0]=imported.record[0];bad.record[0].source=(struct eq_spec){4,{12,-11,0,1,0,0,0,0,0,-12},1,-7};bad.record[0].target=bad.record[0].source;bad.crc=0;bad.crc=crc32(&bad,sizeof(bad));eq_directory=fd;CHECK(raw_save(&bad,0));eq_directory=-1;CHECK(journal_open(0) && !memcmp(&bad,&eq_journal,sizeof(bad)));finish();
 bad.record[0].target.preamp_half_db=-49;bad.crc=0;bad.crc=crc32(&bad,sizeof(bad));eq_directory=fd;CHECK(raw_save(&bad,0));eq_directory=-1;CHECK(!journal_open(0));finish();
 CHECK(!unlinkat(fd,"journal.bin",0));CHECK(!fchmod(fd,0777));CHECK(!journal_open(0));finish();CHECK(!fchmod(fd,0700));close(fd);
 puts("ALL_JOURNAL_FILE_CHECKS_PASSED");return 0;
}
'''


class JournalFiles(unittest.TestCase):
    def test_file_integrity_permissions_and_short_reads(self):
        with tempfile.TemporaryDirectory(prefix='dmg-eq-journal-') as directory:
            path = Path(directory)
            runtime = path/'runtime'
            runtime.mkdir(mode=0o700)
            source, binary = path/'check.c', path/'check'
            source.write_text(HARNESS.replace('EQ_ENGINE_SOURCE', str(ROOT/'tools/native/eq_engine.h')))
            subprocess.run(['gcc', '-std=c11', '-O1', '-g', '-fsanitize=address,undefined',
                            '-fno-omit-frame-pointer', str(source), '-ldl', '-o', str(binary)], check=True)
            result = subprocess.run([str(binary), str(runtime)], capture_output=True, text=True, timeout=30)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn('ALL_JOURNAL_FILE_CHECKS_PASSED', result.stdout)


if __name__ == '__main__':
    unittest.main()
