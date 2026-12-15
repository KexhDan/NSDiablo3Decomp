#ifndef HEADER_CURL_NINTENDO_SOCKET_POSIX_H
#define HEADER_CURL_NINTENDO_SOCKET_POSIX_H
/*
 * The socket API curl sees on the SDK: BSD layouts (sa_len before a one-byte
 * sa_family), BSD option numbers and inline wrappers over nn::socket's C API.
 */
#include <stddef.h>
#include <stdint.h>
#include <sys/types.h>

typedef unsigned int socklen_t;
typedef uint8_t sa_family_t;
typedef uint16_t in_port_t;
typedef uint32_t in_addr_t;

struct in_addr { in_addr_t s_addr; };
struct sockaddr { uint8_t sa_len; sa_family_t sa_family; char sa_data[14]; };
struct sockaddr_in {
  uint8_t sin_len;
  sa_family_t sin_family;
  in_port_t sin_port;
  struct in_addr sin_addr;
  char sin_zero[8];
};
struct sockaddr_storage { uint8_t ss_len; sa_family_t ss_family; char __ss_pad1[6]; int64_t __ss_align; char __ss_pad2[112]; };
struct hostent {
  char *h_name;
  char **h_aliases;
  int h_addrtype;
  int h_length;
  char **h_addr_list;
};
#define h_addr h_addr_list[0]
struct pollfd { int fd; short events; short revents; };
typedef unsigned long nfds_t;

#define AF_UNSPEC 0
#define AF_INET 2
#define PF_UNSPEC AF_UNSPEC
#define PF_INET AF_INET
#define SOCK_STREAM 1
#define SOCK_DGRAM 2
#define IPPROTO_TCP 6
#define IPPROTO_UDP 17
#define SOL_SOCKET 0xffff
#define SO_KEEPALIVE 0x0008
#define SO_NOSIGPIPE 0x0800
#define SO_ERROR 0x1007
#define MSG_PEEK 0x2
#define INADDR_ANY 0

#define POLLIN     0x0001
#define POLLPRI    0x0002
#define POLLOUT    0x0004
#define POLLERR    0x0008
#define POLLHUP    0x0010
#define POLLNVAL   0x0020
#define POLLRDNORM 0x0040
#define POLLRDBAND 0x0080
#define POLLWRNORM 0x0100

#ifdef __cplusplus
extern "C" {
#endif
int nnsocketGetLastErrno(void);
void nnsocketSetLastErrno(int error);
int nnsocketSocket(int domain, int type, int protocol);
int nnsocketClose(int socket);
int nnsocketBind(int socket, const struct sockaddr *pAddress, socklen_t addressLength);
int nnsocketConnect(int socket, const struct sockaddr *pAddress, socklen_t addressLength);
int nnsocketListen(int socket, int backlog);
int nnsocketAccept(int socket, struct sockaddr *pOutAddress, socklen_t *pOutAddressLength);
int nnsocketGetPeerName(int socket, struct sockaddr *pOutAddress, socklen_t *pOutAddressLength);
int nnsocketGetSockName(int socket, struct sockaddr *pOutAddress, socklen_t *pOutAddressLength);
int nnsocketGetSockOpt(int socket, int level, int optionName, void *pOutOptionValue, socklen_t *pOutOptionLength);
int nnsocketSetSockOpt(int socket, int level, int optionName, const void *pOptionValue, socklen_t optionLength);
ssize_t nnsocketSend(int socket, const void *buffer, size_t bufferLength, int flags);
ssize_t nnsocketRecv(int socket, void *outBuffer, size_t outBufferLength, int flags);
int nnsocketPoll(struct pollfd *pSocketDescriptors, nfds_t numberOfDescriptors, int timeoutMilliseconds);
int nnsocketFcntl(int socket, int command, int flags);
uint16_t nnsocketInetHtons(uint16_t hostValue);
uint16_t nnsocketInetNtohs(uint16_t networkValue);
uint32_t nnsocketInetHtonl(uint32_t hostValue);
uint32_t nnsocketInetNtohl(uint32_t networkValue);

static inline int socket(int domain, int type, int protocol) { return nnsocketSocket(domain, type, protocol); }
#define close(s) nnsocketClose(s) /* only ever used on sockets (sclose) */
static inline int bind(int socket, const struct sockaddr *pAddress, socklen_t addressLength) { return nnsocketBind(socket, pAddress, addressLength); }
static inline int connect(int socket, const struct sockaddr *pAddress, socklen_t addressLength) { return nnsocketConnect(socket, pAddress, addressLength); }
static inline int listen(int socket, int backlog) { return nnsocketListen(socket, backlog); }
static inline int accept(int socket, struct sockaddr *pOutAddress, socklen_t *pOutAddressLength) { return nnsocketAccept(socket, pOutAddress, pOutAddressLength); }
static inline int getpeername(int socket, struct sockaddr *pOutAddress, socklen_t *pOutAddressLength) { return nnsocketGetPeerName(socket, pOutAddress, pOutAddressLength); }
static inline int getsockname(int socket, struct sockaddr *pOutAddress, socklen_t *pOutAddressLength) { return nnsocketGetSockName(socket, pOutAddress, pOutAddressLength); }
static inline int getsockopt(int socket, int level, int optionName, void *pOutOptionValue, socklen_t *pOutOptionLength) { return nnsocketGetSockOpt(socket, level, optionName, pOutOptionValue, pOutOptionLength); }
static inline int setsockopt(int socket, int level, int optionName, const void *pOptionValue, socklen_t optionLength) { return nnsocketSetSockOpt(socket, level, optionName, pOptionValue, optionLength); }
static inline ssize_t send(int socket, const void *buffer, size_t bufferLength, int flags) { return nnsocketSend(socket, buffer, bufferLength, flags); }
static inline ssize_t recv(int socket, void *outBuffer, size_t outBufferLength, int flags) { return nnsocketRecv(socket, outBuffer, outBufferLength, flags); }
static inline int poll(struct pollfd *pSocketDescriptors, nfds_t numberOfDescriptors, int timeoutMilliseconds) { return nnsocketPoll(pSocketDescriptors, numberOfDescriptors, timeoutMilliseconds); }
/* some hosts define these as macros in <sys/types.h> */
#undef htons
#undef ntohs
#undef htonl
#undef ntohl
static inline uint16_t htons(uint16_t hostValue) { return nnsocketInetHtons(hostValue); }
static inline uint16_t ntohs(uint16_t networkValue) { return nnsocketInetNtohs(networkValue); }
static inline uint32_t htonl(uint32_t hostValue) { return nnsocketInetHtonl(hostValue); }
static inline uint32_t ntohl(uint32_t networkValue) { return nnsocketInetNtohl(networkValue); }
#ifdef __cplusplus
}
#endif
#endif /* HEADER_CURL_NINTENDO_SOCKET_POSIX_H */
