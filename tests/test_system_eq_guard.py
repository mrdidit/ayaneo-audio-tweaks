"""The Speaker EQ helper's own guard since 2026-12-29: fingerprints computed in its process, and the
quick identity check a running worker may ask for.

Runs the helper's real code on this machine (gcc, address and undefined-behaviour checks) against
copies of the Pocket DS's five guarded files kept in diagnostics. Stand-ins, all test-only:
- the device properties and the root check are those of test_system_eq_dmg_native;
- the guarded paths (/vendor/...) are looked up under a temporary folder holding the copies;
- the helper's transport is the mock of test_system_eq_native (nothing here reaches it).
The arm64 helper itself cannot run here: on a device, a Speaker EQ that works at all is the proof
that its fingerprints equal the pinned ones, which were taken with sha256sum.
"""
from pathlib import Path
import hashlib
import os
import re
import shutil
import subprocess
import tempfile
import unittest

from test_system_eq_native import HARNESS as TRANSACTIONS
from test_system_eq_dmg_native import DEVICE_MOCKS

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / 'tools/native/system_eq.c'
LIBRARIES = ROOT / 'diagnostics/system-eq-investigation/evo-live'
GUARDED = {
    '/vendor/lib64/libagmclient.so': LIBRARIES / 'libagmclient.so',
    '/vendor/lib64/libagm.so': LIBRARIES / 'libagm.so',
    '/vendor/lib64/libar-gsl.so': LIBRARIES / 'libar-gsl.so',
    '/vendor/lib64/vendor.qti.hardware.AGMIPC@1.0-impl.so': LIBRARIES / 'vendor.qti.hardware.AGMIPC@1.0-impl.so',
    '/vendor/etc/acdbdata/kalama_qrd_dvt/QRD_DVT_acdb_cal.acdb': ROOT / 'diagnostics/pocket-ds-20261216/vendor/QRD_DVT_acdb_cal.acdb',
}

STAND_INS = [line for line in DEVICE_MOCKS.splitlines() if line.startswith('#define EQ_GUARD_')]
MAPPED = r'''
static char test_root[600];
static const char *mapped(const char *path){static char full[1024];snprintf(full,sizeof(full),"%s%s",test_root,path);return full;}
#define EQ_GUARD_FINGERPRINT(path,out,id) (test_fingerprints++,file_sha256(mapped(path),(out),(id)))
#define EQ_GUARD_IDENTITY(path,id) (test_identities++,file_identity_at(mapped(path),(id)))
'''

MAIN = r'''
#include <sys/time.h>
#define RECORD_TEXT (EQ_GUARD_FILES*(EQ_GUARD_ENTRY_TEXT+1)+1)
static const char *lib0="/vendor/lib64/libagmclient.so";
static void forget(void){guard_given_count=0;memset(guard_given,0,sizeof(guard_given));test_fingerprints=test_identities=0;}
static int guard(void){eq_device=EQ_DEVICE_UNSELECTED;test_fingerprints=test_identities=0;return support_guard();}
/* One byte of a file changed in place, size and mtime put back: only ctime tells. */
static int flip(const char *path,long offset){
 struct stat before;CHECK(!stat(mapped(path),&before));int fd=open(mapped(path),O_RDWR);CHECK(fd>=0);unsigned char byte;
 CHECK(pread(fd,&byte,1,offset)==1);byte^=1;CHECK(pwrite(fd,&byte,1,offset)==1);
 struct timespec times[2]={before.st_atim,before.st_mtim};CHECK(!futimens(fd,times));CHECK(!close(fd));
 struct stat after;CHECK(!stat(mapped(path),&after));
 CHECK(after.st_size==before.st_size && after.st_ino==before.st_ino && after.st_mtim.tv_sec==before.st_mtim.tv_sec && after.st_mtim.tv_nsec==before.st_mtim.tv_nsec);
 CHECK(after.st_ctim.tv_sec!=before.st_ctim.tv_sec || after.st_ctim.tv_nsec!=before.st_ctim.tv_nsec);
 return 0;
}
int main(int argc,char **argv){
 CHECK(argc==2 && strlen(argv[1])<sizeof(test_root));strcpy(test_root,argv[1]);
 test_model="Pocket DS";test_type="AR11";test_build="01.00_20261226_private_user";
 char record[RECORD_TEXT],again[RECORD_TEXT],text[RECORD_TEXT+16];

 /* 1. No record: all five fingerprints are computed, from the real files, and they are the pinned ones. */
 forget();CHECK(guard() && eq_device==EQ_DEVICE_DS1226);CHECK(test_fingerprints==5 && test_identities==0 && guard_now_count==5);
 guard_text(record);CHECK(strlen(record)==5*176+4);
 for(u32 i=0;i<5;i++){printf("digest %s\n",guard_now[i].hash);CHECK(guard_now[i].id.v[2]>0 && guard_now[i].id.v[1]>0);}
 /* Called again in the same process, as after every request: computed again. */
 CHECK(guard() && test_fingerprints==5 && test_identities==0);

 /* 2. With that record and untouched files: five identity checks, nothing computed, same answer. */
 guard_parse(record);CHECK(guard_given_count==5);
 CHECK(guard() && test_fingerprints==0 && test_identities==5 && guard_now_count==5);
 guard_text(again);CHECK(!strcmp(again,record));
 CHECK(guard() && test_fingerprints==0 && test_identities==5);

 /* 3. Content changed in place, size and mtime as before: ctime moved, so that one file is computed, and refused. */
 usleep(20000);CHECK(!flip(lib0,4096));
 CHECK(!guard());CHECK(test_fingerprints==1 && test_identities==1);
 /* Without a record it is refused as well. */
 forget();CHECK(!guard() && test_fingerprints==1);
 /* Changed back: the old record no longer covers this file (ctime), so it is computed, and accepted. */
 usleep(20000);CHECK(!flip(lib0,4096));guard_parse(record);
 CHECK(guard() && test_fingerprints==1 && test_identities==5);
 /* The record of that round covers it again. */
 guard_text(again);CHECK(strcmp(again,record));guard_parse(again);CHECK(guard() && test_fingerprints==0 && test_identities==5);strcpy(record,again);

 /* 4. The calibration file changed in place: refused, the libraries still taken from the record. */
 usleep(20000);CHECK(!flip("/vendor/etc/acdbdata/kalama_qrd_dvt/QRD_DVT_acdb_cal.acdb",1000));
 CHECK(!guard() && test_fingerprints==1 && test_identities==5);
 usleep(20000);CHECK(!flip("/vendor/etc/acdbdata/kalama_qrd_dvt/QRD_DVT_acdb_cal.acdb",1000));
 CHECK(guard() && test_fingerprints==1 && test_identities==5);guard_text(record);guard_parse(record);

 /* 5. The same content as another file (new inode): computed, accepted. A missing file, a folder: refused. */
 {char moved[1100],copy[1100];snprintf(moved,sizeof(moved),"%s.moved",mapped(lib0));snprintf(copy,sizeof(copy),"%s.copy",mapped(lib0));
  CHECK(!rename(copy,mapped(lib0)));
  CHECK(guard() && test_fingerprints==1 && test_identities==5);
  CHECK(!rename(mapped(lib0),moved));CHECK(!guard() && test_fingerprints==1);forget();CHECK(!guard());
  CHECK(!mkdir(mapped(lib0),0700));guard_parse(record);CHECK(!guard());forget();CHECK(!guard());CHECK(!rmdir(mapped(lib0)));
  CHECK(!rename(moved,mapped(lib0)));forget();CHECK(guard() && test_fingerprints==5);guard_text(record);
 }

 /* 6. A record never stands in for a pinned fingerprint: an entry with the right identity and another
  *    fingerprint is refused, for a library and for the calibration file. */
 for(u32 file=0;file<5;file++){
  strcpy(again,record);char *digit=again+file*177+112+10;*digit=*digit=='0'?'1':'0';
  forget();guard_parse(again);CHECK(guard_given_count==5);CHECK(!guard());CHECK(test_fingerprints==0);
 }
 /* An entry with any other identity is not used at all: the file is computed. */
 for(u32 field=0;field<7;field++){
  strcpy(again,record);char *digit=again+2*177+field*16+15;*digit=*digit=='0'?'1':'0';
  forget();guard_parse(again);CHECK(guard_given_count==5);CHECK(guard() && test_fingerprints==1 && test_identities==5);
 }
 /* A shorter record covers its files only. */
 strcpy(again,record);again[2*177-1]=0;forget();guard_parse(again);CHECK(guard_given_count==2);CHECK(guard() && test_fingerprints==3 && test_identities==2);

 /* 7. Anything that is not exactly a record is no record. */
 {const char *bad[]={"","record","quick","0",":",0,0,0,0,0,0,0};char upper[RECORD_TEXT],shorter[RECORD_TEXT],longer[RECORD_TEXT+8],colon[RECORD_TEXT+8],space[RECORD_TEXT],seven[7*177+8],tail[RECORD_TEXT+8];
  strcpy(upper,record);for(char *c=upper;*c;c++)if(*c>='a'&&*c<='f'){*c=(char)(*c-32);break;}
  strcpy(shorter,record);shorter[strlen(shorter)-1]=0;
  snprintf(longer,sizeof(longer),"%s0",record);snprintf(colon,sizeof(colon),"%s:",record);
  strcpy(space,record);space[40]=' ';
  seven[0]=0;for(int i=0;i<7;i++){strncat(seven,record,176);if(i<6)strcat(seven,":");}
  snprintf(tail,sizeof(tail),"%s\n",record);
  bad[5]=upper;bad[6]=shorter;bad[7]=longer;bad[8]=colon;bad[9]=space;bad[10]=seven;bad[11]=tail;
  for(u32 i=0;i<12;i++){forget();guard_parse(bad[i]);CHECK(guard_given_count==0);CHECK(guard() && test_fingerprints==5 && test_identities==0);}
  /* Six entries are the most (the Pocket FIT Elite guards six files). */
  seven[6*177-1]=0;forget();guard_parse(seven);CHECK(guard_given_count==6);
 }

 /* 8. What the helper takes from its environment, and only there. */
 {char *none[]={"helper",0};char *e1[]={"PATH=/x","EQ_GUARD=record",0},*e2[]={"XEQ_GUARD=record","EQ_GUARD","EQ_GUARDS=record","eq_guard=record","EQ_GUARD=",0},*e3[]={text,0},*e4[]={"EQ_GUARD=quick",0};
  forget();guard_record=0;CHECK(eq_main(1,none,e2)==2 && !guard_record && !guard_given_count);
  CHECK(eq_main(1,none,e4)==2 && !guard_record && !guard_given_count);
  CHECK(eq_main(1,none,0)==2 && !guard_record && !guard_given_count);
  CHECK(eq_main(1,none,e1)==2 && guard_record==1 && !guard_given_count);guard_record=0;
  snprintf(text,sizeof(text),"EQ_GUARD=%s",record);CHECK(eq_main(1,none,e3)==2 && !guard_record && guard_given_count==5);
  /* The route monitor never takes one. */
  {char *routes[]={"helper","--routes",0};forget();guard_record=0;test_build="none";CHECK(eq_main(2,routes,e1)==3 && !guard_record);CHECK(eq_main(2,routes,e3)==3 && !guard_given_count);}
 }
 puts("GUARD_CHECKS_PASSED");return 0;
}
'''

DIGEST = r'''
#define _GNU_SOURCE
#define DMG_EQ_HOST_TEST
#include "eq_platform.h"
int main(int argc,char **argv){
 int bad=0;
 for(int i=1;i<argc;i++){char hash[65];struct eq_file_id id;if(file_sha256(argv[i],hash,&id))printf("%s  %s\n",hash,argv[i]);else{printf("refused  %s\n",argv[i]);bad=1;}}
 return bad;
}
'''


def compile_and_run(test, source, arguments, check=True):
    with tempfile.TemporaryDirectory(prefix='eq-guard-build-') as directory:
        folder = Path(directory); c = folder / 'test.c'; binary = folder / 'test'; c.write_text(source)
        subprocess.run(['gcc', '-std=c11', '-O1', '-g', '-fsanitize=address,undefined', '-fno-omit-frame-pointer',
                        '-Wno-unused-function', '-Wno-format-truncation', '-I', str(ROOT / 'tools/native'), str(c), '-ldl', '-o', str(binary)], check=True)
        result = subprocess.run([str(binary)] + [str(argument) for argument in arguments], capture_output=True, text=True, timeout=120)
        if check:
            test.assertEqual(result.returncode, 0, result.stderr[-3000:] + result.stdout[-3000:])
        return result


class GuardTests(unittest.TestCase):
    def device_copies(self):
        # The vendor's library files are not part of the public sources. Where they are missing, the two tests
        # that need the real files are skipped; in a tree that has them nothing is skipped.
        if not all(copy.is_file() for copy in GUARDED.values()):
            self.skipTest("the copies of the device's library files are not in this tree")

    def test_copies_here_are_the_files_the_helper_pins(self):
        self.device_copies()
        source = SOURCE.read_text()
        accepted = (ROOT / 'tools/native/eq_factory_dsp_profiles.h').read_text()
        for path, copy in GUARDED.items():
            with self.subTest(path=path):
                digest = hashlib.sha256(copy.read_bytes()).hexdigest()
                self.assertIn('"' + path + '"', source)
                if path.endswith('.acdb'):
                    self.assertIn('{"ds1226", "%s", ' % digest, accepted)
                else:
                    self.assertIn('"' + digest + '"', source)

    def test_built_in_sha256_equals_sha256sum(self):
        with tempfile.TemporaryDirectory(prefix='eq-guard-') as directory:
            folder = Path(directory)
            files = []
            # Every length around the block and padding edges and around the read buffer.
            for size in list(range(0, 131)) + [191, 192, 193, 4095, 4096, 65535, 65536, 65537, 65591, 65592, 65593, 131071, 131072, 131073, 3000001]:
                files.append(folder / f'random-{size}'); files[-1].write_bytes(os.urandom(size))
            files.append(folder / 'zeros'); files[-1].write_bytes(bytes(200000))
            files.append(folder / 'abc'); files[-1].write_bytes(b'abc')
            files += [copy for copy in GUARDED.values() if copy.is_file()]
            for copy in sorted((ROOT / 'diagnostics').glob('pocket-*/**/*.so')) + sorted((ROOT / 'diagnostics').glob('pocket-*/**/*acdb_cal.acdb')):
                if copy.is_file() and not copy.is_symlink():
                    files.append(copy)
            self.assertGreater(len(files), 150)
            mine = compile_and_run(self, DIGEST, files).stdout
            theirs = subprocess.run(['sha256sum'] + [str(file) for file in files], capture_output=True, text=True, check=True).stdout
            self.assertEqual(mine, theirs)
            self.assertIn('ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad  ' + str(folder / 'abc') + '\n', mine)
            self.assertIn('e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855  ' + str(folder / 'random-0') + '\n', mine)
            # No fingerprint for what is not a regular, readable file.
            (folder / 'link').symlink_to(folder / 'abc')
            refused = compile_and_run(self, DIGEST, [folder / 'missing', folder, '/dev/null', folder / 'link'], check=False)
            self.assertEqual(refused.returncode, 1)
            # A link is followed, as sha256sum does (the old guard ran sha256sum on the same paths).
            self.assertEqual(refused.stdout.split('\n')[:-1],
                             [f'refused  {folder / "missing"}', f'refused  {folder}', 'refused  /dev/null',
                              'ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad  ' + str(folder / 'link')])

    def test_guard_on_the_real_files_with_and_without_a_record(self):
        self.device_copies()
        mocks = DEVICE_MOCKS
        self.assertEqual(len(STAND_INS), 2)
        for line in STAND_INS:
            mocks = mocks.replace(line + '\n', '')
        mocks += MAPPED
        prefix = TRANSACTIONS.split('int main(void){', 1)[0]
        prefix = prefix.replace('#include "EQ_NATIVE_SOURCE"', mocks + '\n#include "EQ_NATIVE_SOURCE"')
        prefix = prefix.replace('dmg_eq_profiles[snap.routes[0].profile].miid', 'eq_profile(snap.routes[0].profile)->miid')
        with tempfile.TemporaryDirectory(prefix='eq-guard-') as directory:
            root = Path(directory)
            for path, copy in GUARDED.items():
                target = root / path.lstrip('/')
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(copy, target)
            first = root / 'vendor/lib64/libagmclient.so'
            shutil.copyfile(first, Path(str(first) + '.copy'))
            result = compile_and_run(self, (prefix + MAIN).replace('EQ_NATIVE_SOURCE', str(SOURCE)), [root])
            self.assertIn('GUARD_CHECKS_PASSED', result.stdout)
            digests = [line.split()[1] for line in result.stdout.splitlines() if line.startswith('digest ')]
            listed = subprocess.run(['sha256sum'] + [str(copy) for copy in GUARDED.values()], capture_output=True, text=True, check=True).stdout
            self.assertEqual(digests, [line.split()[0] for line in listed.splitlines()])

    def test_helper_starts_no_program_and_keeps_nothing_on_disk_for_its_guard(self):
        source = SOURCE.read_text()
        guard = source.split('/* The guard: the audio libraries', 1)[1].split('static int spec_equal(', 1)[0]
        for word in ('popen', 'sha256sum', 'system(', 'fork', 'exec', 'openat', 'write(', 'renameat', 'guard.bin'):
            self.assertNotIn(word, guard)
        # The three device branches guard the files they guarded before, through one function.
        self.assertEqual(guard.count('return guard_files('), 3)
        self.assertEqual(len(re.findall(r'"/vendor/[^"]+"', guard)), 5 + 1 + 4 + 1 + 4 + 1)
        # Before and after every request, as before.
        main = source.split('static int eq_main(', 1)[1]
        self.assertEqual(main.count('support_guard()'), 2)
        self.assertIn(' alarm(45);if(!support_guard()){eq_error="unsupported_profile_or_libraries";print_result(0,0,"unsupported");return 3;}\n'
                      ' if(guard_record){', main)
        self.assertIn(' if(!eq_io_fatal && !support_guard()){eq_error="profile_or_libraries_changed";failed_count++;}', main)
        # The real fingerprint and identity functions unless a test names others; the build names none.
        self.assertIn('#ifndef EQ_GUARD_FINGERPRINT\n#define EQ_GUARD_FINGERPRINT file_sha256\n#endif\n'
                      '#ifndef EQ_GUARD_IDENTITY\n#define EQ_GUARD_IDENTITY file_identity_at\n#endif\n', source)
        for builder in ('tools/build_system_eq.py', 'tools/build_usb_eq.py', 'tools/build_apk.py'):
            self.assertNotIn('EQ_GUARD', (ROOT / builder).read_text())
        # The helper in the app no longer imports what it needed to start a program.
        symbols = subprocess.run(['readelf', '-Ws', str(ROOT / 'app/src/main/assets/payload/system-eq-native')],
                                 capture_output=True, text=True, check=True).stdout
        for name in ('popen', 'pclose', 'fgets', 'system', 'fork', 'execv'):
            self.assertNotRegex(symbols, r'\b' + name + r'\b')


if __name__ == '__main__':
    unittest.main()
