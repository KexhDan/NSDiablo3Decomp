# libcurl 7.55.1 with Nintendo's changes

The game links the libcurl that Nintendo's SDK shipped. 2.7.7 moved it from 7.42.1 to
**7.55.1**. `lib/` and `src/Programs/Eris/Outputs/Include/curl/` are the upstream release
(curl-7.55.1.tar.xz) reduced to the files this build uses, plus the changes below. The
license is in [COPYING](COPYING).

## Configuration

`lib/curl_config.h` is ours. It was worked out from the binary: HTTP and HTTPS only, the
nn::ssl backend, a threaded resolver over nn::os, zlib content encoding, no IPv6.

- `SIZEOF_TIME_T` and `SIZEOF_OFF_T` are left undefined on purpose. The original caps
  `time_t` at `0x7fffffff` and does not report large file support.
- `fopen`, `fwrite`, `time` and others go to the stand-ins in
  `siglo/curl_nintendo_shim.c`.
- `siglo/include/` has the headers the SDK provides: BSD socket layouts and option
  numbers, its own `ctype.h`, and a `zlib.h` that names zlib 1.2.11, the version curl was
  compiled against (the game links 1.2.3).

## Changes to upstream files

| File | Change |
| --- | --- |
| `curl.h`, `url.c`, `urldata.h` | Nintendo's options 500 to 507 and 900, info code 50, error codes 93 to 98 and SSL backend 30 |
| `url.c` | The system proxy setting, and host names resolved through the NSD |
| `asyn-thread.c`, `hostip.h`, `hostip4.c`, `curl_threads.h` | nn::os threads, and resolver options with cancel handles |
| `easy.c`, `curl_memory.h` | Nintendo's allocator and the resolver thread collector |
| `nonblock.c`, `timeval.c`, `curl_setup*.h` | nn::socket and the system tick |
| `sendf.c`, `strerror.c`, `cookie.c`, `getinfo.c`, `http.c`, `select.c` | Small edits, commented in place |
| `progress.c` | Speeds computed in milliseconds, as in later curl releases |

`lib/vtls/siglo/` and `siglo/` are Nintendo's own files. They have no public source and
are written from the 2.6.2 debug information and the binaries.

## Not matched

Every function was identified. Those still labelled `M` are byte-identical, but refer to
strings or tables whose addresses `tools/check` accepts even when they are wrong, so they
are not promoted. Their strings and tables were compared separately. The exceptions:

- `alloc_addbyter` (`mprintf.c`) picks a different register for one pointer.
- `Curl_cookie_add`, `dprintf_formatf`, `multi_getsock` and `Curl_SigloFreeAligned` are
  byte-identical, but `tools/check` cannot prove their indirect jumps.
