/*
 * curl 7.55.1 as Nintendo's SDK builds it for the Switch: HTTP and HTTPS only,
 * nn::ssl for TLS, a threaded resolver over nn::os, zlib content encoding and
 * no IPv6. Not an upstream file; the values are inferred from the binary.
 *
 * SIZEOF_TIME_T is left out on purpose: the original takes curl_setup.h's
 * default, so it caps time_t values at 0x7fffffff.
 */
#define OS "Nintendo"
#define HTTP_ONLY
#define CURL_DISABLE_LDAP 1
#define CURL_DISABLE_LDAPS 1
#define CURL_DISABLE_NTLM 1
#define CURL_DISABLE_TLS_SRP 1
#define CURL_DISABLE_SMB 1
#define USE_SSL 1
#define USE_NNSSL 1
#define HAVE_STDLIB_H 1
#define HAVE_STRING_H 1
#define HAVE_SYS_TYPES_H 1
#define HAVE_SYS_SOCKET_H 1
#define HAVE_SYS_TIME_H 1
#define HAVE_SYS_SELECT_H 1
#define HAVE_SYS_STAT_H 1
#define HAVE_TIME_H 1
#define TIME_WITH_SYS_TIME 1
#define HAVE_NETDB_H 1
#define HAVE_NETINET_IN_H 1
#define HAVE_NETINET_TCP_H 1
#define HAVE_ARPA_INET_H 1
#define HAVE_FCNTL_H 1
#define HAVE_ERRNO_H 1
#define HAVE_UNISTD_H 1
#define HAVE_POLL_H 1
#define HAVE_POLL 1
#define HAVE_POLL_FINE 1
#define HAVE_SELECT 1
#define HAVE_SOCKET 1
#define HAVE_GETTIMEOFDAY 1
#define HAVE_STRTOLL 1
#define HAVE_LONGLONG 1
#define HAVE_BOOL_T 1
#define HAVE_STDBOOL_H 1
#define HAVE_STRDUP 1
#define HAVE_STRUCT_TIMEVAL 1
#define HAVE_SIG_ATOMIC_T 1
#define HAVE_SOCKADDR_IN6_SIN6_SCOPE_ID 1
#define HAVE_VARIADIC_MACROS_C99 1
#define HAVE_GETHOSTBYNAME 1
#define SELECT_TYPE_ARG1 int
#define SELECT_TYPE_ARG234 fd_set *
#define SELECT_TYPE_ARG5 struct timeval *
#define SEND_TYPE_ARG1 int
#define SEND_QUAL_ARG2 const
#define SEND_TYPE_ARG2 void *
#define SEND_TYPE_ARG3 size_t
#define SEND_TYPE_ARG4 int
#define SEND_TYPE_RETV ssize_t
#define HAVE_SEND 1
#define RECV_TYPE_ARG1 int
#define RECV_TYPE_ARG2 void *
#define RECV_TYPE_ARG3 size_t
#define RECV_TYPE_ARG4 int
#define RECV_TYPE_RETV ssize_t
#define HAVE_RECV 1
#define SIZEOF_INT 4
#define SIZEOF_SHORT 2
#define SIZEOF_LONG 8
#define SIZEOF_SIZE_T 8
/* SIZEOF_OFF_T is left out too: the original does not report large file support */
#define STDC_HEADERS 1
#define HAVE_LIBZ 1
#define HAVE_ZLIB_H 1
#define USE_THREADS_SIGLO 1
#include <stdio.h>
#include <errno.h>
#include <time.h>
#include <sys/types.h>
#include <sys/stat.h>

/* siglo/curl_nintendo_shim.c stands in for parts of the C library. */
size_t nnCurlShim_fwrite(const void *ptr, size_t size, size_t nmemb, FILE *stream);
size_t nnCurlShim_fread(void *ptr, size_t size, size_t nmemb, FILE *stream);
int nnCurlShim_fputs(const char *s, FILE *stream);
int nnCurlShim_fflush(FILE *fp);
int nnCurlShim_fclose(FILE *fp);
FILE *nnCurlShim_fopen(const char *path, const char *mode);
char *nnCurlShim_fgets(char *s, int size, FILE *stream);
int nnCurlShim_fseek(FILE *stream, long offset, int whence);
int nnCurlShim_stat(const char *path, struct stat *buf);
time_t nnCurlShim_time(time_t *timep);
int nnCurlShim_vfprintf(FILE *stream, const char *format, __builtin_va_list args);
int nnCurlShim_fprintf(FILE *stream, const char *format, ...);
/* these two are also used as function pointers */
#define fwrite nnCurlShim_fwrite
#define fread nnCurlShim_fread
#define fputs(s, fp) nnCurlShim_fputs(s, fp)
#define fflush(fp) nnCurlShim_fflush(fp)
#define fclose(fp) nnCurlShim_fclose(fp)
#define fopen(p, m) nnCurlShim_fopen(p, m)
#define fgets(s, n, fp) nnCurlShim_fgets(s, n, fp)
#define fseek(fp, o, w) nnCurlShim_fseek(fp, o, w)
#define stat(p, b) nnCurlShim_stat(p, b)
#define time(t) nnCurlShim_time(t)
