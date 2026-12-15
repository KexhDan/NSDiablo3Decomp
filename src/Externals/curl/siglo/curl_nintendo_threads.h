#ifndef HEADER_CURL_NINTENDO_THREADS_H
#define HEADER_CURL_NINTENDO_THREADS_H
/* curl_threads.h types over nn::os, and the resolver options nn::socket takes. */
#include <stddef.h>
#include <stdint.h>

typedef union nnosMutexType { uint8_t buf[32]; void *alignment_holder; } nnosMutexType;
void nnosInitializeMutex(nnosMutexType *mutex, _Bool recursive, int lockLevel);
void nnosFinalizeMutex(nnosMutexType *mutex);
void nnosLockMutex(nnosMutexType *mutex);
void nnosUnlockMutex(nnosMutexType *mutex);
void nnosSleepThread(int64_t nanoSeconds);

typedef struct Curl_SigloThreadContext Curl_SigloThreadContext;

#define CURL_STDCALL
#define curl_mutex_t           nnosMutexType
#define curl_thread_t          Curl_SigloThreadContext *
#define curl_thread_t_null     NULL
#define Curl_mutex_init(m)     nnosInitializeMutex(m, 0, 1)
#define Curl_mutex_acquire(m)  nnosLockMutex(m)
#define Curl_mutex_release(m)  nnosUnlockMutex(m)
#define Curl_mutex_destroy(m)  nnosFinalizeMutex(m)

Curl_SigloThreadContext *Curl_thread_create(unsigned int (*func)(void *), void *arg);
void Curl_thread_destroy(Curl_SigloThreadContext *hnd);
int Curl_thread_join(Curl_SigloThreadContext **hnd);

#endif /* HEADER_CURL_NINTENDO_THREADS_H */
