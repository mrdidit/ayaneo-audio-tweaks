#ifndef DMG_EQ_PLATFORM_H
#define DMG_EQ_PLATFORM_H
/* Android arm64 ABI declarations. No borrowed host libc headers in native build. */
#ifdef DMG_EQ_HOST_TEST
#include <stdio.h>
#include <stdlib.h>
#include <stdint.h>
#include <string.h>
#include <unistd.h>
#include <fcntl.h>
#include <sys/stat.h>
#include <sys/file.h>
#include <dlfcn.h>
#include <errno.h>
typedef uint32_t u32;
typedef uint64_t u64;
extern int __system_property_get(const char *,char *);
#define eq_errno errno
#else
typedef unsigned int u32;
typedef unsigned long u64;
typedef unsigned long size_t;
typedef long ssize_t;
extern int printf(const char *,...);
extern int snprintf(char *,size_t,const char *,...);
extern int sscanf(const char *,const char *,...);
extern int fflush(void *);
extern void *memset(void *,int,size_t);
extern void *memcpy(void *,const void *,size_t);
extern int memcmp(const void *,const void *,size_t);
extern void *memchr(const void *,int,size_t);
extern int strcmp(const char *,const char *);
extern size_t strlen(const char *);
extern char *strrchr(const char *,int);
extern char *strchr(const char *,int);
extern int open(const char *,int,...);
extern int openat(int,const char *,int,...);
extern int close(int);
extern ssize_t read(int,void *,size_t);
extern ssize_t write(int,const void *,size_t);
extern ssize_t pread(int,void *,size_t,long);
extern int fsync(int);
extern int fchmod(int,unsigned int);
extern int renameat(int,const char *,int,const char *);
extern int unlinkat(int,const char *,int);
extern int flock(int,int);
extern unsigned int getuid(void);
extern unsigned int alarm(unsigned int);
extern int __system_property_get(const char *,char *);
extern void *popen(const char *,const char *);
extern char *fgets(char *,int,void *);
extern int pclose(void *);
extern void *dlopen(const char *,int);
extern void *dlsym(void *,const char *);
extern int *__errno(void);
#define eq_errno (*__errno())
extern void __libc_init(void *,void (*)(void),int (*)(int,char **,char **),const void *) __attribute__((noreturn));
#define O_RDONLY 0
#define O_WRONLY 1
#define O_RDWR 2
#define O_CREAT 64
#define O_EXCL 128
#define O_TRUNC 512
/* arm64 values (asm/fcntl.h), not asm-generic: 65536 and 131072 are O_DIRECT and O_LARGEFILE
 * there, which f2fs rejects on a directory. */
#define O_DIRECTORY 040000
#define O_NOFOLLOW 0100000
#define O_CLOEXEC 524288
#define LOCK_SH 1
#define LOCK_EX 2
#define LOCK_NB 4
/* bionic arm64 struct stat has the Linux asm-generic 128-byte layout. */
struct stat {u64 st_dev,st_ino;u32 st_mode,st_nlink,st_uid,st_gid;u64 st_rdev,pad1;long st_size;int st_blksize,pad2;long st_blocks,st_atime;u64 st_atime_nsec;long st_mtime;u64 st_mtime_nsec;long st_ctime;u64 st_ctime_nsec;u32 unused[2];};
extern int fstat(int,struct stat *);
_Static_assert(sizeof(struct stat)==128,"bionic arm64 stat ABI");
#endif
_Static_assert(sizeof(u32)==4 && sizeof(u64)==8 && sizeof(size_t)==8,"arm64 widths");
static u32 get32(const void *v){const unsigned char *p=v;return (u32)p[0]|(u32)p[1]<<8|(u32)p[2]<<16|(u32)p[3]<<24;}
static u32 get16(const void *v){const unsigned char *p=v;return (u32)p[0]|(u32)p[1]<<8;}
static u64 get64(const void *v){const unsigned char *p=v;return (u64)get32(p)|(u64)get32(p+4)<<32;}
static void put32(void *v,u32 x){unsigned char *p=v;for(int i=0;i<4;i++)p[i]=(unsigned char)(x>>(i*8));}
static void put16(void *v,u32 x){unsigned char *p=v;p[0]=(unsigned char)x;p[1]=(unsigned char)(x>>8);}
static u64 pointer64(const void *p){return get64(p)&0x00ffffffffffffffUL;}
static int read_file(const char *p,void *b,size_t cap){
 int fd=open(p,O_RDONLY|O_CLOEXEC|O_NOFOLLOW);if(fd<0)return -1;size_t used=0;int ok=1;
 while(used<cap){ssize_t n=read(fd,(unsigned char *)b+used,cap-used);if(n<0){ok=0;break;}if(!n)break;used+=(size_t)n;}
 if(ok && used==cap){unsigned char extra;ssize_t n=read(fd,&extra,1);if(n!=0)ok=0;}close(fd);return ok?(int)used:-1;
}
static int property_is(const char *name,const char *expected){char value[128]={0};int n=__system_property_get(name,value);return n>=0 && n<128 && !strcmp(value,expected);}
static int decimal(const char *s,u64 *v){*v=0;if(!*s)return 0;for(int n=0;*s;s++,n++){if(n>=16 || *s<'0' || *s>'9')return 0;*v=*v*10+*s-'0';}return 1;}
static int file_hash(const char *command,char out[65]){char line[512]={0},extra[2];void *f=popen(command,"r");if(!f)return 0;int ok=fgets(line,sizeof(line),f)!=0;for(int i=0;i<64 && ok;i++)if(!((line[i]>='0'&&line[i]<='9')||(line[i]>='a'&&line[i]<='f')))ok=0;if(line[64]!=' ' || fgets(extra,sizeof(extra),f))ok=0;int rc=pclose(f);if(ok && !rc){memcpy(out,line,64);out[64]=0;return 1;}return 0;}
/* SHA-256 (FIPS 180-4) of a file, computed in this process: no program is started. The file's
 * identity (device, inode, size, mtime and ctime with their nanoseconds) is taken from the open
 * file before and after reading; a file that moved under the read has no fingerprint. */
struct eq_file_id {u64 v[7];};
static void file_identity(const struct stat *st,struct eq_file_id *id){
 id->v[0]=(u64)st->st_dev;id->v[1]=(u64)st->st_ino;id->v[2]=(u64)st->st_size;
#ifdef DMG_EQ_HOST_TEST
 id->v[3]=(u64)st->st_mtim.tv_sec;id->v[4]=(u64)st->st_mtim.tv_nsec;id->v[5]=(u64)st->st_ctim.tv_sec;id->v[6]=(u64)st->st_ctim.tv_nsec;
#else
 id->v[3]=(u64)st->st_mtime;id->v[4]=st->st_mtime_nsec;id->v[5]=(u64)st->st_ctime;id->v[6]=st->st_ctime_nsec;
#endif
}
/* The identity alone, of a regular file, as sha256sum would open it (links followed). */
static int file_identity_at(const char *path,struct eq_file_id *id){
 int fd=open(path,O_RDONLY|O_CLOEXEC);if(fd<0)return 0;struct stat st;int ok=!fstat(fd,&st) && (st.st_mode&0170000)==0100000;if(ok)file_identity(&st,id);close(fd);return ok;
}
static const u32 sha256_k[64]={0x428a2f98u,0x71374491u,0xb5c0fbcfu,0xe9b5dba5u,0x3956c25bu,0x59f111f1u,0x923f82a4u,0xab1c5ed5u,0xd807aa98u,0x12835b01u,0x243185beu,0x550c7dc3u,0x72be5d74u,0x80deb1feu,0x9bdc06a7u,0xc19bf174u,0xe49b69c1u,0xefbe4786u,0x0fc19dc6u,0x240ca1ccu,0x2de92c6fu,0x4a7484aau,0x5cb0a9dcu,0x76f988dau,0x983e5152u,0xa831c66du,0xb00327c8u,0xbf597fc7u,0xc6e00bf3u,0xd5a79147u,0x06ca6351u,0x14292967u,0x27b70a85u,0x2e1b2138u,0x4d2c6dfcu,0x53380d13u,0x650a7354u,0x766a0abbu,0x81c2c92eu,0x92722c85u,0xa2bfe8a1u,0xa81a664bu,0xc24b8b70u,0xc76c51a3u,0xd192e819u,0xd6990624u,0xf40e3585u,0x106aa070u,0x19a4c116u,0x1e376c08u,0x2748774cu,0x34b0bcb5u,0x391c0cb3u,0x4ed8aa4au,0x5b9cca4fu,0x682e6ff3u,0x748f82eeu,0x78a5636fu,0x84c87814u,0x8cc70208u,0x90befffau,0xa4506cebu,0xbef9a3f7u,0xc67178f2u};
static u32 sha256_rotate(u32 x,u32 n){return x>>n|x<<(32-n);}
static void sha256_block(u32 s[8],const unsigned char *p){
 u32 w[64];for(u32 i=0;i<16;i++)w[i]=(u32)p[i*4]<<24|(u32)p[i*4+1]<<16|(u32)p[i*4+2]<<8|(u32)p[i*4+3];
 for(u32 i=16;i<64;i++)w[i]=w[i-16]+(sha256_rotate(w[i-15],7)^sha256_rotate(w[i-15],18)^w[i-15]>>3)+w[i-7]+(sha256_rotate(w[i-2],17)^sha256_rotate(w[i-2],19)^w[i-2]>>10);
 u32 a=s[0],b=s[1],c=s[2],d=s[3],e=s[4],f=s[5],g=s[6],h=s[7];
 for(u32 i=0;i<64;i++){
  u32 t1=h+(sha256_rotate(e,6)^sha256_rotate(e,11)^sha256_rotate(e,25))+((e&f)^(~e&g))+sha256_k[i]+w[i];
  u32 t2=(sha256_rotate(a,2)^sha256_rotate(a,13)^sha256_rotate(a,22))+((a&b)^(a&c)^(b&c));
  h=g;g=f;f=e;e=d+t1;d=c;c=b;b=a;a=t1+t2;
 }
 s[0]+=a;s[1]+=b;s[2]+=c;s[3]+=d;s[4]+=e;s[5]+=f;s[6]+=g;s[7]+=h;
}
static unsigned char sha256_buffer[65536];
static int file_sha256(const char *path,char out[65],struct eq_file_id *id){
 int fd=open(path,O_RDONLY|O_CLOEXEC);if(fd<0)return 0;struct stat st;struct eq_file_id after;
 if(fstat(fd,&st) || (st.st_mode&0170000)!=0100000){close(fd);return 0;}file_identity(&st,id);
 u32 s[8]={0x6a09e667u,0xbb67ae85u,0x3c6ef372u,0xa54ff53au,0x510e527fu,0x9b05688cu,0x1f83d9abu,0x5be0cd19u};u64 total=0;size_t have=0;int ok=1;
 for(;;){
  ssize_t n=read(fd,sha256_buffer+have,sizeof(sha256_buffer)-have);if(n<0){ok=0;break;}if(!n)break;have+=(size_t)n;total+=(u64)n;
  if(have==sizeof(sha256_buffer)){for(size_t o=0;o<have;o+=64)sha256_block(s,sha256_buffer+o);have=0;}
 }
 if(ok){
  size_t o=0;for(;o+64<=have;o+=64)sha256_block(s,sha256_buffer+o);
  unsigned char tail[128];size_t rest=have-o,end=rest<56?64:128;u64 bits=total*8;memset(tail,0,sizeof(tail));memcpy(tail,sha256_buffer+o,rest);tail[rest]=0x80;
  for(u32 i=0;i<8;i++)tail[end-1-i]=(unsigned char)(bits>>(i*8));
  sha256_block(s,tail);if(end==128)sha256_block(s,tail+64);
  if(fstat(fd,&st))ok=0;else{file_identity(&st,&after);if(memcmp(&after,id,sizeof(after)) || id->v[2]!=total)ok=0;}
 }
 close(fd);if(!ok)return 0;
 static const char digits[]="0123456789abcdef";
 for(u32 i=0;i<32;i++){u32 byte=s[i/4]>>(24-8*(i%4))&255;out[i*2]=digits[byte>>4];out[i*2+1]=digits[byte&15];}
 out[64]=0;return 1;
}
#endif
