#ifndef HEADER_CURL_NINTENDO_RESOLVER_H
#define HEADER_CURL_NINTENDO_RESOLVER_H
/* nn::socket resolver options, as the original DWARF describes them. */
#include <stddef.h>
#include <stdint.h>
struct hostent;

typedef enum nnsocketResolverOptionKey {
  nnsocketResolverOptionKey_GetCancelHandleInteger = 10001,
  nnsocketResolverOptionKey_SetCancelHandleInteger = 20001,
  nnsocketResolverOptionKey_RequestEnableServiceDiscoveryBoolean = 30001,
  nnsocketResolverOptionKey_RequestCancelHandleInteger = 30002,
  nnsocketResolverOptionKey_RequestEnableDnsCacheBoolean = 30003
} nnsocketResolverOptionKey;
typedef enum nnsocketResolverOptionType {
  nnsocketResolverOptionType_Boolean = 100,
  nnsocketResolverOptionType_Integer = 101
} nnsocketResolverOptionType;
typedef struct nnsocketResolverOption {
  nnsocketResolverOptionKey key;
  nnsocketResolverOptionType type;
  size_t size;
  union {
    _Bool booleanValue; int integerValue; uint32_t unsigned32Value;
    uint64_t unsigned64Value; double doubleValue; const char *pointerValue;
  } data;
} nnsocketResolverOption;
int nnsocketResolverGetOption(nnsocketResolverOption *option, nnsocketResolverOptionKey key);
int nnsocketResolverSetOption(const nnsocketResolverOption *option);
struct hostent *nnCurlShim_gethostbyname(const char *name, nnsocketResolverOption *options, size_t resolverOptionCount);

#endif /* HEADER_CURL_NINTENDO_RESOLVER_H */
