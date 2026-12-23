/*
 * tlg2png.c — Fast standalone KiriKiri 2 TLG6.0 (+ TLG0.0 sds wrapper) -> PNG decoder.
 * Part of Luminous Rabbit. Uses only standard C + libpng.
 *
 * Build:
 *   gcc -O3 -Wall -Wextra tools/tlg2png.c -o build/tlg2png -lpng -lz
 *
 * Usage:
 *   tlg2png <input.tlg> <output.png>
 */

#include <png.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define TLG6_W_BLOCK_SIZE 8
#define TLG6_H_BLOCK_SIZE 8
#define TLG6_GOLOMB_N_COUNT 4
#define TLG6_LEADING_ZERO_TABLE_BITS 12
#define TLG6_LEADING_ZERO_TABLE_SIZE (1 << TLG6_LEADING_ZERO_TABLE_BITS)

static uint8_t g_leading_zero_table[TLG6_LEADING_ZERO_TABLE_SIZE];
static uint8_t g_golomb_bit_length_table[TLG6_GOLOMB_N_COUNT * 2 * 128][TLG6_GOLOMB_N_COUNT];
static const int g_golomb_compression_limit = 3;

static uint32_t read_u32_le(const uint8_t *p) {
    return (uint32_t)p[0] | ((uint32_t)p[1] << 8) | ((uint32_t)p[2] << 16) | ((uint32_t)p[3] << 24);
}

static void init_tables(void) {
    static int initialized = 0;
    if (initialized) return;
    initialized = 1;

    for (int i = 0; i < TLG6_LEADING_ZERO_TABLE_SIZE; ++i) {
        int cnt = 0;
        int j = 1;
        while (j != TLG6_LEADING_ZERO_TABLE_SIZE && !(i & j)) {
            j <<= 1;
            ++cnt;
        }
        ++cnt;
        if (j == TLG6_LEADING_ZERO_TABLE_SIZE) cnt = 0;
        g_leading_zero_table[i] = (uint8_t)cnt;
    }

    static const int golomb_counts[TLG6_GOLOMB_N_COUNT][9] = {
        {3, 7, 15, 27, 63, 108, 223, 448, 130},
        {3, 5, 13, 24, 51,  95, 192, 384, 257},
        {2, 5, 12, 21, 39,  86, 155, 320, 384},
        {2, 3,  9, 18, 33,  61, 129, 258, 511},
    };
    for (int n = 0; n < TLG6_GOLOMB_N_COUNT; ++n) {
        int a = 0;
        for (int i = 0; i < 9; ++i) {
            int count = golomb_counts[n][i];
            for (int j = 0; j < count && a < TLG6_GOLOMB_N_COUNT * 2 * 128; ++j)
                g_golomb_bit_length_table[a++][n] = (uint8_t)i;
        }
    }
    (void)g_golomb_compression_limit;
}

static void decode_golomb_values(int8_t *pixelbuf, int pixel_count, const uint8_t *bit_pool,
                                 const uint8_t *bit_pool_end, int is_first) {
    int n = TLG6_GOLOMB_N_COUNT - 1;
    int a = 0;
    int bit_pos = 1;
    uint8_t zero = (*bit_pool & 1) ? 0 : 1;
    uint8_t *limit = (uint8_t *)pixelbuf + (size_t)pixel_count * 4;

    while ((uint8_t *)pixelbuf < limit && bit_pool < bit_pool_end) {
        int count;
        uint32_t t = read_u32_le(bit_pool) >> bit_pos;
        int b = g_leading_zero_table[t & (TLG6_LEADING_ZERO_TABLE_SIZE - 1)];
        int bit_count = b;
        while (!b && bit_pool < bit_pool_end) {
            bit_count += TLG6_LEADING_ZERO_TABLE_BITS;
            bit_pos += TLG6_LEADING_ZERO_TABLE_BITS;
            bit_pool += bit_pos >> 3;
            bit_pos &= 7;
            if (bit_pool >= bit_pool_end) break;
            t = read_u32_le(bit_pool) >> bit_pos;
            b = g_leading_zero_table[t & (TLG6_LEADING_ZERO_TABLE_SIZE - 1)];
            bit_count += b;
        }
        bit_pos += b;
        bit_pool += bit_pos >> 3;
        bit_pos &= 7;
        if (bit_count <= 0) break;

        --bit_count;
        count = 1 << bit_count;
        t = (bit_pool < bit_pool_end) ? read_u32_le(bit_pool) : 0;
        count += (int)((t >> bit_pos) & (uint32_t)(count - 1));
        bit_pos += bit_count;
        bit_pool += bit_pos >> 3;
        bit_pos &= 7;

        if (zero) {
            do {
                if (is_first) *(uint32_t *)pixelbuf = 0;
                else *pixelbuf = 0;
                pixelbuf += 4;
            } while (--count && (uint8_t *)pixelbuf < limit);
            zero ^= 1;
        } else {
            do {
                int ai = a;
                if (ai < 0) ai = 0;
                if (ai >= TLG6_GOLOMB_N_COUNT * 2 * 128) ai = TLG6_GOLOMB_N_COUNT * 2 * 128 - 1;
                int k = g_golomb_bit_length_table[ai][n];
                int v, sign;
                t = (bit_pool < bit_pool_end) ? read_u32_le(bit_pool) >> bit_pos : 0;
                if (t) {
                    b = g_leading_zero_table[t & (TLG6_LEADING_ZERO_TABLE_SIZE - 1)];
                    bit_count = b;
                    while (!b && bit_pool < bit_pool_end) {
                        bit_count += TLG6_LEADING_ZERO_TABLE_BITS;
                        bit_pos += TLG6_LEADING_ZERO_TABLE_BITS;
                        bit_pool += bit_pos >> 3;
                        bit_pos &= 7;
                        if (bit_pool >= bit_pool_end) break;
                        t = read_u32_le(bit_pool) >> bit_pos;
                        b = g_leading_zero_table[t & (TLG6_LEADING_ZERO_TABLE_SIZE - 1)];
                        bit_count += b;
                    }
                    --bit_count;
                } else {
                    bit_pool += 5;
                    bit_count = bit_pool[-1];
                    bit_pos = 0;
                    t = (bit_pool < bit_pool_end) ? read_u32_le(bit_pool) : 0;
                    b = 0;
                }
                v = (bit_count << k) + (int)((t >> b) & (uint32_t)((1 << k) - 1));
                sign = (v & 1) - 1;
                v >>= 1;
                a += v;
                int8_t val = (int8_t)((v ^ sign) + sign + 1);
                if (is_first) *(uint32_t *)pixelbuf = (uint8_t)val;
                else *pixelbuf = val;
                pixelbuf += 4;
                bit_pos += b + k;
                bit_pool += bit_pos >> 3;
                bit_pos &= 7;
                if (--n < 0) {
                    a >>= 1;
                    n = TLG6_GOLOMB_N_COUNT - 1;
                }
            } while (--count && (uint8_t *)pixelbuf < limit && bit_pool < bit_pool_end);
            zero ^= 1;
        }
    }
}

static uint32_t make_gt_mask(uint32_t a, uint32_t b) {
    uint32_t tmp2 = ~b;
    uint32_t tmp = ((a & tmp2) + (((a ^ tmp2) >> 1) & 0x7F7F7F7Fu)) & 0x80808080u;
    tmp = ((tmp >> 7) + 0x7F7F7F7Fu) ^ 0x7F7F7F7Fu;
    return tmp;
}

static uint32_t packed_bytes_add(uint32_t a, uint32_t b) {
    uint32_t tmp = (uint32_t)((((a & b) << 1) + ((a ^ b) & 0xFEFEFEFEu)) & 0x01010100u);
    return a + b - tmp;
}

static uint32_t med2(uint32_t a, uint32_t b, uint32_t c) {
    uint32_t aa_gt_bb = make_gt_mask(a, b);
    uint32_t a_xor_b_and_aa_gt_bb = (a ^ b) & aa_gt_bb;
    uint32_t aa = a_xor_b_and_aa_gt_bb ^ a;
    uint32_t bb = a_xor_b_and_aa_gt_bb ^ b;
    uint32_t n = make_gt_mask(c, bb);
    uint32_t nn = make_gt_mask(aa, c);
    uint32_t m = ~(n | nn);
    return (n & aa) | (nn & bb) | ((bb & m) - (c & m) + (aa & m));
}

static uint32_t avg2(uint32_t a, uint32_t b) {
    return (a & b) + (((a ^ b) & 0xFEFEFEFEu) >> 1) + ((a ^ b) & 0x01010101u);
}

static void do_line(uint32_t *prevline, uint32_t *curline, int width, int start_block, int block_limit,
                    const uint8_t *filtertypes, int skipblockbytes, const uint32_t *in, uint32_t initialp,
                    int oddskip, int dir) {
    uint32_t p, up;
    int step, i;
    if (start_block) {
        prevline += start_block * TLG6_W_BLOCK_SIZE;
        curline += start_block * TLG6_W_BLOCK_SIZE;
        p = curline[-1];
        up = prevline[-1];
    } else {
        p = up = initialp;
    }
    in += skipblockbytes * start_block;
    step = (dir & 1) ? 1 : -1;

    for (i = start_block; i < block_limit; ++i) {
        int w = width - i * TLG6_W_BLOCK_SIZE;
        if (w > TLG6_W_BLOCK_SIZE) w = TLG6_W_BLOCK_SIZE;
        int ww = w;
        if (step == -1) in += ww - 1;
        if (i & 1) in += oddskip * ww;

        int f = filtertypes[i];
        int use_med = (f & 1) == 0;
        int code = f >> 1;

        /* Colour correlation filter per block (exact TVPGL TLG6 mapping: arg1->B[0:7], arg2->G[8:15], arg3->R[16:23]) */
        #define APPLY_PIX(dst_expr, v_in) do { \
            uint32_t _t = (v_in); \
            uint8_t _ib = (uint8_t)_t, _ig = (uint8_t)(_t >> 8), _ir = (uint8_t)(_t >> 16), _a = (uint8_t)(_t >> 24); \
            uint8_t _b = _ib, _g = _ig, _r = _ir; \
            switch (code) { \
            case 0:  _b = _ib;                 _g = _ig;                 _r = _ir;                 break; \
            case 1:  _b = _ib+_ig;             _g = _ig;                 _r = _ir+_ig;             break; \
            case 2:  _b = _ib;                 _g = _ig+_ib;             _r = _ir+_ib+_ig;         break; \
            case 3:  _b = _ib+_ir+_ig;         _g = _ig+_ir;             _r = _ir;                 break; \
            case 4:  _b = _ib+_ir;             _g = _ig+_ib+_ir;         _r = _ir+_ib+_ir+_ig;     break; \
            case 5:  _b = _ib+_ir;             _g = _ig+_ib+_ir;         _r = _ir;                 break; \
            case 6:  _b = _ib+_ig;             _g = _ig;                 _r = _ir;                 break; \
            case 7:  _b = _ib;                 _g = _ig+_ib;             _r = _ir;                 break; \
            case 8:  _b = _ib;                 _g = _ig;                 _r = _ir+_ig;             break; \
            case 9:  _b = _ib+_ig+_ir+_ib;     _g = _ig+_ir+_ib;         _r = _ir+_ib;             break; \
            case 10: _b = _ib+_ir;             _g = _ig+_ir;             _r = _ir;                 break; \
            case 11: _b = _ib;                 _g = _ig+_ib;             _r = _ir+_ib;             break; \
            case 12: _b = _ib;                 _g = _ig+_ir+_ib;         _r = _ir+_ib;             break; \
            case 13: _b = _ib+_ig;             _g = _ig+_ir+_ib+_ig;     _r = _ir+_ib+_ig;         break; \
            case 14: _b = _ib+_ig+_ir;         _g = _ig+_ir;             _r = _ir+_ib+_ig+_ir;     break; \
            case 15: _b = _ib;                 _g = _ig+(_ib<<1);        _r = _ir+(_ib<<1);        break; \
            } \
            uint32_t _d = (uint32_t)_b | ((uint32_t)_g << 8) | ((uint32_t)_r << 16) | ((uint32_t)_a << 24); \
            uint32_t _u = *prevline; \
            p = packed_bytes_add(_d, use_med ? med2(p, _u, up) : avg2(p, _u)); \
            up = _u; \
            *curline = p; \
            curline++; prevline++; in += step; \
        } while (0)

        do {
            APPLY_PIX(0, *in);
        } while (--w);
        #undef APPLY_PIX

        in += skipblockbytes + (step == 1 ? -ww : 1);
        if (i & 1) in -= oddskip * ww;
    }
}

static uint8_t *decompress_lzss(const uint8_t *in, size_t in_size, size_t out_size) {
    uint8_t *out = (uint8_t *)calloc(1, out_size);
    if (!out) return NULL;
    uint8_t text[4096];
    uint32_t *tp = (uint32_t *)text;
    for (uint32_t i = 0; i < 32u * 0x01010101u; i += 0x01010101u) {
        for (uint32_t j = 0; j < 16u * 0x01010101u; j += 0x01010101u) {
            tp[0] = i;
            tp[1] = j;
            tp += 2;
        }
    }
    int r = 0;
    size_t ip = 0, op = 0;
    unsigned int flags = 0;
    while (op < out_size && ip < in_size) {
        if (((flags >>= 1) & 0x100) == 0) {
            flags = (unsigned int)in[ip++] | 0xFF00u;
            if (ip >= in_size) break;
        }
        if (flags & 1) {
            if (ip + 1 >= in_size) break;
            unsigned int mpos = in[ip++];
            unsigned int hi = in[ip++];
            mpos |= (hi & 0x0Fu) << 8;
            unsigned int mlen = (hi & 0xF0u) >> 4;
            if (mlen == 15) {
                if (ip >= in_size) break;
                mlen += in[ip++];
            }
            mlen += 3;
            while (mlen-- && op < out_size) {
                uint8_t c = text[mpos++ & 4095];
                out[op++] = c;
                text[r++ & 4095] = c;
            }
        } else {
            uint8_t c = in[ip++];
            out[op++] = c;
            text[r++ & 4095] = c;
        }
    }
    return out;
}

static int decode_tlg6(const uint8_t *data, size_t size, int *out_w, int *out_h, uint8_t **out_rgba) {
    if (size < 11 + 15) return -1;
    if (memcmp(data, "TLG0.0\0sds\x1a", 11) == 0) {
        /* Unwrap SDS container: 11 magic + 4 raw_len */
        uint32_t raw_len = read_u32_le(data + 11);
        data += 15;
        size -= 15;
        if (raw_len < size) size = raw_len;
    }
    if (size < 11 + 22 || memcmp(data, "TLG6.0\0raw\x1a", 11) != 0) {
        fprintf(stderr, "Unsupported TLG header\n");
        return -1;
    }

    init_tables();

    size_t pos = 11;
    int colors = data[pos++];
    if (colors != 1 && colors != 3 && colors != 4) return -1;
    int flag = data[pos++]; /* data flag */
    int type = data[pos++]; /* color type */
    int golomb_type = data[pos++]; /* external golomb table */
    (void)flag; (void)type; (void)golomb_type;

    int width = (int)read_u32_le(data + pos); pos += 4;
    int height = (int)read_u32_le(data + pos); pos += 4;
    int max_bit_length = (int)read_u32_le(data + pos); pos += 4;
    int x_block_count = (width - 1) / TLG6_W_BLOCK_SIZE + 1;
    int y_block_count = (height - 1) / TLG6_H_BLOCK_SIZE + 1;
    int main_count = width / TLG6_W_BLOCK_SIZE;
    int fraction = width - main_count * TLG6_W_BLOCK_SIZE;
    (void)main_count; (void)fraction;

    if (width <= 0 || height <= 0 || width > 8192 || height > 8192) return -1;
    if (pos + 4 > size) return -1;
    uint32_t ft_size = read_u32_le(data + pos); pos += 4;
    if (pos + ft_size > size) return -1;
    uint8_t *filtertypes = decompress_lzss(data + pos, ft_size, (size_t)x_block_count * (size_t)y_block_count);
    pos += ft_size;
    if (!filtertypes) return -1;

    uint32_t *zero_line = (uint32_t *)malloc((size_t)width * sizeof(uint32_t));
    if (zero_line) {
        const uint32_t fill = (colors == 3) ? 0xFF000000u : 0x00000000u;
        for (int i = 0; i < width; ++i) zero_line[i] = fill;
    }
    uint32_t *pixelbuf = (uint32_t *)calloc((size_t)width * TLG6_H_BLOCK_SIZE, sizeof(uint32_t));
    size_t bit_pool_cap = (size_t)max_bit_length / 8 + 64;
    uint8_t *bit_pool = (uint8_t *)malloc(bit_pool_cap);
    uint8_t *rgba = (uint8_t *)malloc((size_t)width * (size_t)height * 4);
    if (!zero_line || !pixelbuf || !bit_pool || !rgba) {
        free(filtertypes); free(zero_line); free(pixelbuf); free(bit_pool); free(rgba);
        return -1;
    }

    uint32_t *prevline = zero_line;
    for (int y = 0; y < height; y += TLG6_H_BLOCK_SIZE) {
        int ylim = y + TLG6_H_BLOCK_SIZE;
        if (ylim >= height) ylim = height;
        int pixel_count = (ylim - y) * width;

        for (int c = 0; c < colors; ++c) {
            if (pos + 4 > size) goto fail;
            int bit_length = (int)read_u32_le(data + pos); pos += 4;
            int method = (bit_length >> 30) & 3;
            bit_length &= 0x3FFFFFFF;
            size_t byte_length = (size_t)(bit_length + 7) / 8;
            if (pos + byte_length > size) goto fail;
            if (byte_length + 16 > bit_pool_cap) {
                bit_pool_cap = byte_length + 64;
                uint8_t *np = (uint8_t *)realloc(bit_pool, bit_pool_cap);
                if (!np) goto fail;
                bit_pool = np;
            }
            if (method == 0) {
                memset(bit_pool, 0, byte_length + 16);
                memcpy(bit_pool, data + pos, byte_length);
                pos += byte_length;
                decode_golomb_values((int8_t *)pixelbuf + c, pixel_count, bit_pool, bit_pool + byte_length + 4, c == 0);
            } else {
                fprintf(stderr, "Unsupported TLG6 bit method %d\n", method);
                goto fail;
            }
        }
        if (colors == 1) {
            for (int i = 0; i < pixel_count; ++i) {
                uint32_t g = pixelbuf[i] & 0xFFu;
                pixelbuf[i] = 0xFF000000u | (g << 16) | (g << 8) | g;
            }
        }

        int ft_idx = (y / TLG6_H_BLOCK_SIZE) * x_block_count;
        int skipbytes = (ylim - y) * TLG6_W_BLOCK_SIZE;
        for (int yy = y; yy < ylim; ++yy) {
            uint32_t *curline = (uint32_t *)(rgba + (size_t)yy * (size_t)width * 4);
            int dir = (yy & 1) ^ 1;
            int oddskip = ((ylim - yy - 1) - (yy - y));
            uint32_t init_p = (colors == 3) ? 0xFF000000u : 0x00000000u;
            if (main_count) {
                int start = ((width < TLG6_W_BLOCK_SIZE) ? width : TLG6_W_BLOCK_SIZE) * (yy - y);
                do_line(prevline, curline, width, 0, main_count, filtertypes + ft_idx, skipbytes,
                        pixelbuf + start, init_p, oddskip, dir);
            }
            if (main_count != x_block_count) {
                int ww = fraction;
                if (ww > TLG6_W_BLOCK_SIZE) ww = TLG6_W_BLOCK_SIZE;
                int start = ww * (yy - y);
                do_line(prevline, curline, width, main_count, x_block_count, filtertypes + ft_idx, skipbytes,
                        pixelbuf + start, init_p, oddskip, dir);
            }
            prevline = curline;
        }
    }

    /* Convert BGRA -> RGBA (and force opaque alpha for 3-channel images) */
    size_t total = (size_t)width * (size_t)height;
    for (size_t i = 0; i < total; ++i) {
        uint8_t *px = rgba + i * 4;
        uint8_t b = px[0];
        px[0] = px[2];
        px[2] = b;
        if (colors == 3) px[3] = 255;
    }

    free(filtertypes); free(zero_line); free(pixelbuf); free(bit_pool);
    *out_w = width; *out_h = height; *out_rgba = rgba;
    return 0;

fail:
    free(filtertypes); free(zero_line); free(pixelbuf); free(bit_pool); free(rgba);
    return -1;
}

static int write_png(const char *path, int w, int h, const uint8_t *rgba) {
    FILE *fp = fopen(path, "wb");
    if (!fp) return -1;
    png_structp png = png_create_write_struct(PNG_LIBPNG_VER_STRING, NULL, NULL, NULL);
    if (!png) { fclose(fp); return -1; }
    png_infop info = png_create_info_struct(png);
    if (!info) { png_destroy_write_struct(&png, NULL); fclose(fp); return -1; }
    if (setjmp(png_jmpbuf(png))) { png_destroy_write_struct(&png, &info); fclose(fp); return -1; }
    png_init_io(png, fp);
    png_set_IHDR(png, info, (png_uint_32)w, (png_uint_32)h, 8, PNG_COLOR_TYPE_RGBA,
                 PNG_INTERLACE_NONE, PNG_COMPRESSION_TYPE_DEFAULT, PNG_FILTER_TYPE_DEFAULT);
    png_write_info(png, info);
    for (int y = 0; y < h; ++y)
        png_write_row(png, (png_const_bytep)(rgba + (size_t)y * (size_t)w * 4));
    png_write_end(png, NULL);
    png_destroy_write_struct(&png, &info);
    fclose(fp);
    return 0;
}

int main(int argc, char **argv) {
    if (argc != 3) {
        fprintf(stderr, "Usage: tlg2png <input.tlg> <output.png>\n");
        return 2;
    }
    FILE *fp = fopen(argv[1], "rb");
    if (!fp) { perror(argv[1]); return 1; }
    fseek(fp, 0, SEEK_END);
    long sz = ftell(fp);
    fseek(fp, 0, SEEK_SET);
    if (sz <= 0) { fclose(fp); return 1; }
    uint8_t *buf = (uint8_t *)malloc((size_t)sz);
    if (!buf || fread(buf, 1, (size_t)sz, fp) != (size_t)sz) {
        free(buf); fclose(fp); return 1;
    }
    fclose(fp);

    int w = 0, h = 0;
    uint8_t *rgba = NULL;
    if (decode_tlg6(buf, (size_t)sz, &w, &h, &rgba) != 0) {
        fprintf(stderr, "Failed to decode %s\n", argv[1]);
        free(buf);
        return 1;
    }
    free(buf);

    int rc = write_png(argv[2], w, h, rgba);
    free(rgba);
    if (rc != 0) {
        fprintf(stderr, "Failed to write %s\n", argv[2]);
        return 1;
    }
    printf("OK %s -> %s (%dx%d)\n", argv[1], argv[2], w, h);
    return 0;
}
