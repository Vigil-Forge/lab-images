/*
 * b64_ntop() for musl: glibc provides it in libresolv, musl does not.
 * netcat-openbsd only uses it in socks.c, for proxy authentication.
 * Written for VigilForge's lab image; released under the BSD-3-Clause
 * licence, like netcat-openbsd itself.
 *
 * Encodes srclength bytes of src as base64 (RFC 4648, with '=' padding)
 * into target, NUL-terminated. Returns the length written (without the
 * NUL), or -1 if target is too small.
 */
#include <stddef.h>

int
b64_ntop(unsigned char const *src, size_t srclength, char *target, size_t targsize)
{
	static const char alphabet[] =
	    "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";
	size_t datalength = 0;

	while (srclength > 0) {
		unsigned char in[3] = { 0, 0, 0 };
		size_t n = srclength >= 3 ? 3 : srclength;
		for (size_t i = 0; i < n; i++)
			in[i] = src[i];
		src += n;
		srclength -= n;

		if (datalength + 4 >= targsize)
			return -1;
		target[datalength++] = alphabet[in[0] >> 2];
		target[datalength++] = alphabet[((in[0] & 0x03) << 4) | (in[1] >> 4)];
		target[datalength++] = n > 1 ? alphabet[((in[1] & 0x0f) << 2) | (in[2] >> 6)] : '=';
		target[datalength++] = n > 2 ? alphabet[in[2] & 0x3f] : '=';
	}
	if (datalength >= targsize)
		return -1;
	target[datalength] = '\0';
	return (int)datalength;
}
