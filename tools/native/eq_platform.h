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
#endif
