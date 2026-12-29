// Minimal standalone CLI wrapper for MIT-licensed Entis ERI/MIO/NOA/MEI decoders.
// Uses EriReader.cs, ErisaMatrix.cs, ErisaNemesis.cs, MioDecoder.cs from morkt/GARbro (MIT).

using System;
using System.Collections.Generic;
using System.IO;
using System.Text;
using GameRes;
using GameRes.Formats.Entis;
using GameRes.Utility;

namespace System.Windows.Media
{
    public struct Color
    {
        public byte A, R, G, B;
        public static Color FromArgb(byte a, byte r, byte g, byte b)
        {
            return new Color { A = a, R = r, G = g, B = b };
        }
    }

    public struct PixelFormat
    {
        public string Name;
        public PixelFormat(string name) { Name = name; }
        public override string ToString() { return Name; }
    }

    public static class PixelFormats
    {
        public static readonly PixelFormat Bgra32 = new PixelFormat("Bgra32");
        public static readonly PixelFormat Bgr32 = new PixelFormat("Bgr32");
        public static readonly PixelFormat Bgr24 = new PixelFormat("Bgr24");
        public static readonly PixelFormat Bgr555 = new PixelFormat("Bgr555");
        public static readonly PixelFormat Gray8 = new PixelFormat("Gray8");
        public static readonly PixelFormat Indexed8 = new PixelFormat("Indexed8");
    }
}

namespace System.Windows.Media.Imaging
{
    public class BitmapPalette
    {
        public Color[] Colors { get; private set; }
        public BitmapPalette(Color[] colors) { Colors = colors; }
    }
}

namespace GameRes
{
    public class InvalidFormatException : Exception
    {
        public InvalidFormatException() : base("Invalid Entis format") { }
        public InvalidFormatException(string msg) : base(msg) { }
    }

    public class ImageMetaData
    {
        public uint Width;
        public uint Height;
        public int OffsetX;
        public int OffsetY;
        public int BPP;
    }

    public class InputProxyStream : Stream
    {
        protected Stream BaseStream;
        private readonly bool _leaveOpen;
        public InputProxyStream(Stream input, bool leaveOpen = false)
        {
            BaseStream = input;
            _leaveOpen = leaveOpen;
        }
        public override bool CanRead { get { return BaseStream.CanRead; } }
        public override bool CanSeek { get { return BaseStream.CanSeek; } }
        public override bool CanWrite { get { return false; } }
        public override long Length { get { return BaseStream.Length; } }
        public override long Position
        {
            get { return BaseStream.Position; }
            set { BaseStream.Position = value; }
        }
        public override void Flush() { }
        public override int Read(byte[] buffer, int offset, int count) { return BaseStream.Read(buffer, offset, count); }
        public override long Seek(long offset, SeekOrigin origin) { return BaseStream.Seek(offset, origin); }
        public override void SetLength(long value) { throw new NotSupportedException(); }
        public override void Write(byte[] buffer, int offset, int count) { throw new NotSupportedException(); }
        protected override void Dispose(bool disposing)
        {
            if (disposing && !_leaveOpen && BaseStream != null)
            {
                BaseStream.Dispose();
                BaseStream = null;
            }
            base.Dispose(disposing);
        }
    }

    namespace Utility
    {
        public static class LittleEndian
        {
            public static uint ToUInt32(byte[] buf, int index)
            {
                return (uint)(buf[index] | (buf[index + 1] << 8) | (buf[index + 2] << 16) | (buf[index + 3] << 24));
            }
            public static void Pack(short value, byte[] buf, int index)
            {
                buf[index] = (byte)(value & 0xFF);
                buf[index + 1] = (byte)((value >> 8) & 0xFF);
            }
            public static void Pack(uint value, byte[] buf, int index)
            {
                buf[index] = (byte)(value & 0xFF);
                buf[index + 1] = (byte)((value >> 8) & 0xFF);
                buf[index + 2] = (byte)((value >> 16) & 0xFF);
                buf[index + 3] = (byte)((value >> 24) & 0xFF);
            }
        }
    }
}

namespace GameRes.Formats.Entis
{
    public enum CvType
    {
        Lossless_EMI = 0x03010000,
        Lossless_ERI = 0x03020000,
        DCT_ERI      = 0x00000001,
        LOT_ERI      = 0x00000005,
        LOT_ERI_MSS  = 0x00000105,
    }

    public enum EriCode
    {
        ArithmeticCode   = 32,
        RunlengthGamma   = -1,
        RunlengthHuffman = -4,
        Nemesis          = -16,
    }

    [Flags]
    public enum EriType
    {
        RGB         = 0x00000001,
        Gray        = 0x00000002,
        BGR         = 0x00000003,
        YUV         = 0x00000004,
        HSB         = 0x00000006,
        RGBA        = 0x04000001,
        BGRA        = 0x04000003,
        Mask        = 0x0000FFFF,
        WithPalette = 0x01000000,
        UseClipping = 0x02000000,
        WithAlpha   = 0x04000000,
        SideBySide  = 0x10000000,
    }

    public enum EriSampling
    {
        YUV_4_4_4 = 0x00040404,
        YUV_4_2_2 = 0x00040202,
        YUV_4_1_1 = 0x00040101,
    }

    internal class EriFileHeader
    {
        public int Version, ContainedFlag, KeyFrameCount, FrameCount, AllFrameTime;
    }

    internal class EriMetaData : ImageMetaData
    {
        public int StreamPos;
        public int Version;
        public CvType Transformation;
        public EriCode Architecture;
        public EriType FormatType;
        public bool VerticalFlip;
        public int ClippedPixel;
        public EriSampling SamplingFlags;
        public ulong QuantumizedBits;
        public ulong AllottedBits;
        public int BlockingDegree;
        public int LappedBlock;
        public int FrameTransform;
        public int FrameDegree;
        public EriFileHeader Header;
        public string Description;
    }

    internal abstract class ERISADecodeContext
    {
        protected int m_nIntBufCount;
        protected uint m_dwIntBuffer;
        protected uint m_nBufferingSize;
        protected uint m_nBufCount;
        protected byte[] m_ptrBuffer;
        protected int m_ptrNextBuf;
        protected Stream m_pFile;
        protected ERISADecodeContext m_pContext;

        public ERISADecodeContext(uint nBufferingSize)
        {
            m_nIntBufCount = 0;
            m_nBufferingSize = (nBufferingSize + 0x03u) & ~0x03u;
            m_nBufCount = 0;
            m_ptrBuffer = new byte[nBufferingSize];
        }

        public void AttachInputFile(Stream file) { m_pFile = file; m_pContext = null; }
        public void AttachInputContext(ERISADecodeContext ctx) { m_pFile = null; m_pContext = ctx; }

        public uint ReadNextData(byte[] ptrBuffer, uint nBytes)
        {
            if (m_pFile != null) return (uint)m_pFile.Read(ptrBuffer, 0, (int)nBytes);
            if (m_pContext != null) return m_pContext.DecodeBytes(ptrBuffer, nBytes);
            throw new ApplicationException("Uninitialized ERISA context");
        }

        public abstract uint DecodeBytes(Array ptrDst, uint nCount);

        protected bool PrefetchBuffer()
        {
            if (0 == m_nIntBufCount)
            {
                if (0 == m_nBufCount)
                {
                    m_ptrNextBuf = 0;
                    m_nBufCount = ReadNextData(m_ptrBuffer, m_nBufferingSize);
                    if (0 == m_nBufCount) return false;
                    if (0 != (m_nBufCount & 0x03))
                    {
                        uint i = m_nBufCount;
                        m_nBufCount += 4 - (m_nBufCount & 0x03);
                        while (i < m_nBufCount) m_ptrBuffer[i++] = 0;
                    }
                }
                m_nIntBufCount = 32;
                m_dwIntBuffer = ((uint)m_ptrBuffer[m_ptrNextBuf] << 24)
                    | ((uint)m_ptrBuffer[m_ptrNextBuf + 1] << 16)
                    | ((uint)m_ptrBuffer[m_ptrNextBuf + 2] << 8)
                    | (uint)m_ptrBuffer[m_ptrNextBuf + 3];
                m_ptrNextBuf += 4;
                m_nBufCount -= 4;
            }
            return true;
        }

        public void FlushBuffer() { m_nIntBufCount = 0; m_nBufCount = 0; }

        public int GetABit()
        {
            if (!PrefetchBuffer()) return 1;
            int v = ((int)m_dwIntBuffer) >> 31;
            --m_nIntBufCount;
            m_dwIntBuffer <<= 1;
            return v;
        }

        public uint GetNBits(int n)
        {
            uint code = 0;
            while (n != 0)
            {
                if (!PrefetchBuffer()) break;
                int copy = Math.Min(n, m_nIntBufCount);
                code = (code << copy) | (m_dwIntBuffer >> (32 - copy));
                n -= copy;
                m_nIntBufCount -= copy;
                m_dwIntBuffer <<= copy;
            }
            return code;
        }
    }
}

static class EntisCli
{
    static string ReadTag(BinaryReader r)
    {
        byte[] b = r.ReadBytes(8);
        if (b.Length < 8) throw new EndOfStreamException();
        return Encoding.ASCII.GetString(b);
    }

    static bool FindSection(BinaryReader r, string want, out long len)
    {
        while (r.BaseStream.Position + 16 <= r.BaseStream.Length)
        {
            string id = ReadTag(r);
            len = r.ReadInt64();
            if (len < 0) return false;
            if (id == want) return true;
            r.BaseStream.Seek(len, SeekOrigin.Current);
        }
        len = 0;
        return false;
    }

    static EriMetaData ParseEriHeader(BinaryReader r, out MioInfoHeader mioInfo, out long streamPos)
    {
        mioInfo = null;
        streamPos = 0;
        r.BaseStream.Position = 0x40;
        string hdrTag = ReadTag(r);
        long hdrLen = r.ReadInt64();
        if (hdrTag != "Header  " || hdrLen <= 0) throw new InvalidFormatException("Missing Header");
        streamPos = 0x50 + hdrLen;
        long left = hdrLen;
        EriFileHeader fh = null;
        EriMetaData info = null;
        while (left >= 16)
        {
            string id = ReadTag(r);
            long len = r.ReadInt64();
            left -= 16;
            if (len < 0 || len > left) break;
            long next = r.BaseStream.Position + len;
            if (id == "FileHdr " && len >= 20)
            {
                fh = new EriFileHeader
                {
                    Version = r.ReadInt32(),
                    ContainedFlag = r.ReadInt32(),
                    KeyFrameCount = r.ReadInt32(),
                    FrameCount = r.ReadInt32(),
                    AllFrameTime = r.ReadInt32(),
                };
            }
            else if (id == "ImageInf" && len >= 68)
            {
                int ver = r.ReadInt32();
                info = new EriMetaData { StreamPos = (int)streamPos, Version = ver };
                info.Transformation = (CvType)r.ReadInt32();
                info.Architecture = (EriCode)r.ReadInt32();
                info.FormatType = (EriType)r.ReadInt32();
                int w = r.ReadInt32();
                int h = r.ReadInt32();
                info.Width = (uint)Math.Abs(w);
                info.Height = (uint)Math.Abs(h);
                info.VerticalFlip = h < 0;
                info.BPP = r.ReadInt32();
                info.ClippedPixel = r.ReadInt32();
                info.SamplingFlags = (EriSampling)r.ReadInt32();
                info.QuantumizedBits = r.ReadUInt64();
                info.AllottedBits = r.ReadUInt64();
                info.BlockingDegree = r.ReadInt32();
                info.LappedBlock = r.ReadInt32();
                info.FrameTransform = r.ReadInt32();
                info.FrameDegree = r.ReadInt32();
            }
            else if (id == "SoundInf" && len >= 40)
            {
                mioInfo = new MioInfoHeader
                {
                    Version = r.ReadInt32(),
                    Transformation = (CvType)r.ReadInt32(),
                    Architecture = (EriCode)r.ReadInt32(),
                    ChannelCount = r.ReadInt32(),
                    SamplesPerSec = r.ReadUInt32(),
                    BlocksetCount = r.ReadUInt32(),
                    SubbandDegree = r.ReadInt32(),
                    AllSampleCount = r.ReadUInt32(),
                    LappedDegree = r.ReadUInt32(),
                    BitsPerSample = r.ReadUInt32(),
                };
            }
            r.BaseStream.Position = next;
            left -= len;
        }
        if (info != null && fh != null) info.Header = fh;
        return info;
    }

    static byte[] DecodeEriToRgba(byte[] data, out int width, out int height, out bool hasAlpha)
    {
        using (var ms = new MemoryStream(data))
        using (var r = new BinaryReader(ms))
        {
            MioInfoHeader unused;
            long streamPos;
            var info = ParseEriHeader(r, out unused, out streamPos);
            if (info == null) throw new InvalidFormatException("No ImageInf");
            System.Windows.Media.Color[] palette = null;
            ms.Position = streamPos;
            long secLen;
            if (!FindSection(r, "Stream  ", out secLen)) throw new InvalidFormatException("No Stream");
            long streamStart = ms.Position;
            long streamEnd = streamStart + secLen;
            ms.Position = streamStart;
            if (!FindSection(r, "ImageFrm", out secLen))
            {
                // Palette may precede ImageFrm
                ms.Position = streamStart;
                long palLen;
                if (FindSection(r, "Palette ", out palLen))
                {
                    int n = (int)(palLen / 4);
                    palette = new System.Windows.Media.Color[n];
                    for (int i = 0; i < n; ++i)
                    {
                        byte b = r.ReadByte(), g = r.ReadByte(), red = r.ReadByte(), a = r.ReadByte();
                        palette[i] = System.Windows.Media.Color.FromArgb(a, red, g, b);
                    }
                    if (!FindSection(r, "ImageFrm", out secLen)) throw new InvalidFormatException("No ImageFrm");
                }
                else throw new InvalidFormatException("No ImageFrm");
            }
            long frmStart = ms.Position;
            if (secLen <= 0 || frmStart + secLen > streamEnd) secLen = streamEnd - frmStart;
            using (var sub = new MemoryStream(data, (int)frmStart, (int)secLen, false))
            {
                var reader = new EriReader(sub, info, palette);
                reader.DecodeImage();
                return ConvertReaderToRgba(reader, out width, out height, out hasAlpha);
            }
        }
    }

    static byte[] ConvertReaderToRgba(EriReader reader, out int w, out int h, out bool hasAlpha)
    {
        w = (int)reader.Info.Width;
        h = (int)reader.Info.Height;
        int stride = reader.Stride;
        byte[] src = reader.Data;
        var fmt = reader.Format.Name;
        hasAlpha = fmt == "Bgra32";
        byte[] rgba = new byte[w * h * 4];
        for (int y = 0; y < h; ++y)
        {
            int sy = y * stride;
            int dy = y * w * 4;
            if (fmt == "Bgra32")
            {
                for (int x = 0; x < w; ++x)
                {
                    rgba[dy + x * 4 + 0] = src[sy + x * 4 + 2];
                    rgba[dy + x * 4 + 1] = src[sy + x * 4 + 1];
                    rgba[dy + x * 4 + 2] = src[sy + x * 4 + 0];
                    rgba[dy + x * 4 + 3] = src[sy + x * 4 + 3];
                }
            }
            else if (fmt == "Bgr32")
            {
                for (int x = 0; x < w; ++x)
                {
                    rgba[dy + x * 4 + 0] = src[sy + x * 4 + 2];
                    rgba[dy + x * 4 + 1] = src[sy + x * 4 + 1];
                    rgba[dy + x * 4 + 2] = src[sy + x * 4 + 0];
                    rgba[dy + x * 4 + 3] = 255;
                }
            }
            else if (fmt == "Bgr24")
            {
                for (int x = 0; x < w; ++x)
                {
                    rgba[dy + x * 4 + 0] = src[sy + x * 3 + 2];
                    rgba[dy + x * 4 + 1] = src[sy + x * 3 + 1];
                    rgba[dy + x * 4 + 2] = src[sy + x * 3 + 0];
                    rgba[dy + x * 4 + 3] = 255;
                }
            }
            else if (fmt == "Gray8")
            {
                for (int x = 0; x < w; ++x)
                {
                    byte v = src[sy + x];
                    rgba[dy + x * 4 + 0] = v;
                    rgba[dy + x * 4 + 1] = v;
                    rgba[dy + x * 4 + 2] = v;
                    rgba[dy + x * 4 + 3] = 255;
                }
            }
            else if (fmt == "Indexed8" && reader.Palette != null)
            {
                for (int x = 0; x < w; ++x)
                {
                    var c = reader.Palette.Colors[src[sy + x]];
                    rgba[dy + x * 4 + 0] = c.R;
                    rgba[dy + x * 4 + 1] = c.G;
                    rgba[dy + x * 4 + 2] = c.B;
                    rgba[dy + x * 4 + 3] = 255;
                }
            }
        }
        return rgba;
    }

    static void WritePam(string path, byte[] rgba, int w, int h)
    {
        Directory.CreateDirectory(Path.GetDirectoryName(Path.GetFullPath(path)));
        using (var fs = File.Create(path))
        {
            byte[] hdr = Encoding.ASCII.GetBytes(
                string.Format("P7\nWIDTH {0}\nHEIGHT {1}\nDEPTH 4\nMAXVAL 255\nTUPLTYPE RGB_ALPHA\nENDHDR\n", w, h));
            fs.Write(hdr, 0, hdr.Length);
            fs.Write(rgba, 0, rgba.Length);
        }
    }

    static void WriteWav(string path, byte[] pcm, int channels, uint sampleRate, uint bitsPerSample)
    {
        Directory.CreateDirectory(Path.GetDirectoryName(Path.GetFullPath(path)));
        using (var bw = new BinaryWriter(File.Create(path)))
        {
            int blockAlign = channels * (int)(bitsPerSample / 8);
            uint byteRate = sampleRate * (uint)blockAlign;
            bw.Write(Encoding.ASCII.GetBytes("RIFF"));
            bw.Write((uint)(36 + pcm.Length));
            bw.Write(Encoding.ASCII.GetBytes("WAVEfmt "));
            bw.Write((uint)16);
            bw.Write((ushort)1);
            bw.Write((ushort)channels);
            bw.Write(sampleRate);
            bw.Write(byteRate);
            bw.Write((ushort)blockAlign);
            bw.Write((ushort)bitsPerSample);
            bw.Write(Encoding.ASCII.GetBytes("data"));
            bw.Write((uint)pcm.Length);
            bw.Write(pcm);
        }
    }

    static byte[] DecodeMioToPcm(byte[] data, out MioInfoHeader info)
    {
        using (var ms = new MemoryStream(data))
        using (var r = new BinaryReader(ms))
        {
            long streamPos;
            ParseEriHeader(r, out info, out streamPos);
            if (info == null) throw new InvalidFormatException("No SoundInf");
            ms.Position = streamPos;
            long streamLen;
            if (!FindSection(r, "Stream  ", out streamLen)) throw new InvalidFormatException("No Stream");
            long streamEnd = ms.Position + streamLen;
            var chunks = new List<Tuple<MioDataHeader, long, int>>();
            long totalSamples = 0;
            while (ms.Position + 16 <= streamEnd)
            {
                string id = ReadTag(r);
                long clen = r.ReadInt64();
                long cpos = ms.Position;
                if (id == "SoundStm" && clen >= 8)
                {
                    var hdr = new MioDataHeader
                    {
                        Version = r.ReadByte(),
                        Flags = r.ReadByte(),
                    };
                    r.ReadInt16();
                    hdr.SampleCount = r.ReadUInt32();
                    chunks.Add(Tuple.Create(hdr, cpos + 8, (int)(clen - 8)));
                    totalSamples += hdr.SampleCount;
                }
                ms.Position = cpos + clen;
            }
            int sampleBytes = info.ChannelCount * (int)(info.BitsPerSample / 8);
            byte[] pcm = new byte[totalSamples * sampleBytes];
            var dec = new MioDecoder(info);
            var ctx = new HuffmanDecodeContext(0x10000);
            int wavePos = 0;
            foreach (var ch in chunks)
            {
                using (var csub = new MemoryStream(data, (int)ch.Item2, ch.Item3, false))
                {
                    ctx.AttachInputFile(csub);
                    if (!dec.DecodeSound(ctx, ch.Item1, pcm, wavePos))
                        throw new InvalidFormatException("DecodeSound failed");
                    wavePos += (int)ch.Item1.SampleCount * sampleBytes;
                }
            }
            return pcm;
        }
    }

    static List<Tuple<string, long, long>> ReadNoaEntries(string path)
    {
        var list = new List<Tuple<string, long, long>>();
        using (var fs = File.OpenRead(path))
        using (var r = new BinaryReader(fs))
        {
            fs.Position = 0x40;
            string tag = ReadTag(r);
            if (tag != "DirEntry") throw new InvalidFormatException("Not NOA DirEntry");
            r.ReadUInt64(); // recSize
            uint count = r.ReadUInt32();
            var enc = Encoding.GetEncoding(932);
            for (uint i = 0; i < count; ++i)
            {
                ulong size = r.ReadUInt64();
                r.ReadUInt32(); // attr
                uint crypt = r.ReadUInt32();
                ulong offset = r.ReadUInt64();
                r.ReadUInt64(); // ts
                r.ReadUInt32(); // extra
                uint nameLen = r.ReadUInt32();
                byte[] nb = r.ReadBytes((int)nameLen);
                string name = enc.GetString(nb).TrimEnd(new char[] { '\0' });
                if (crypt == 0)
                    list.Add(Tuple.Create(name, (long)offset, (long)size));
            }
        }
        return list;
    }

    static byte[] ReadNoaEntryBytes(FileStream fs, BinaryReader r, long offset, long size)
    {
        fs.Position = 0x40 + offset;
        string tag = ReadTag(r);
        if (tag == "filedata")
        {
            long fsz = r.ReadInt64();
            return r.ReadBytes((int)fsz);
        }
        fs.Position = offset;
        return r.ReadBytes((int)size);
    }

    static int Main(string[] args)
    {
        if (args.Length < 3)
        {
            Console.Error.WriteLine("Usage: EntisCli.exe <eri|mio|eri-noa|mio-noa|mei-video|mei-audio> <input> <output>");
            return 2;
        }
        string mode = args[0], inp = args[1], outp = args[2];
        try
        {
            if (mode == "mei-audio")
            {
                byte[] data = File.ReadAllBytes(inp);
                using (var ms = new MemoryStream(data))
                using (var r = new BinaryReader(ms))
                {
                    MioInfoHeader mioInfo;
                    long streamPos;
                    ParseEriHeader(r, out mioInfo, out streamPos);
                    if (mioInfo == null) throw new InvalidFormatException("No SoundInf in MEI");
                    ms.Position = streamPos;
                    long streamLen;
                    if (!FindSection(r, "Stream  ", out streamLen)) throw new InvalidFormatException("No Stream in MEI");
                    long streamEnd = ms.Position + streamLen;
                    var chunks = new List<Tuple<MioDataHeader, long, int>>();
                    long totalSamples = 0;
                    while (ms.Position + 16 <= streamEnd)
                    {
                        string id = ReadTag(r);
                        long clen = r.ReadInt64();
                        long cpos = ms.Position;
                        if (id == "SoundStm" && clen >= 8)
                        {
                            var hdr = new MioDataHeader { Version = r.ReadByte(), Flags = r.ReadByte() };
                            r.ReadInt16();
                            hdr.SampleCount = r.ReadUInt32();
                            chunks.Add(Tuple.Create(hdr, cpos + 8, (int)(clen - 8)));
                            totalSamples += hdr.SampleCount;
                        }
                        ms.Position = cpos + clen;
                    }
                    int sampleBytes = mioInfo.ChannelCount * (int)(mioInfo.BitsPerSample / 8);
                    byte[] pcm = new byte[totalSamples * sampleBytes];
                    var dec = new MioDecoder(mioInfo);
                    var ctx = new HuffmanDecodeContext(0x10000);
                    int wavePos = 0;
                    foreach (var ch in chunks)
                    {
                        using (var csub = new MemoryStream(data, (int)ch.Item2, ch.Item3, false))
                        {
                            ctx.AttachInputFile(csub);
                            if (!dec.DecodeSound(ctx, ch.Item1, pcm, wavePos))
                                throw new InvalidFormatException("MEI DecodeSound failed");
                            wavePos += (int)ch.Item1.SampleCount * sampleBytes;
                        }
                    }
                    WriteWav(outp, pcm, mioInfo.ChannelCount, mioInfo.SamplesPerSec, mioInfo.BitsPerSample);
                    Console.WriteLine("MEI audio {0}ch {1}Hz samples={2} -> {3}", mioInfo.ChannelCount, mioInfo.SamplesPerSec, totalSamples, outp);
                }
                return 0;
            }
            if (mode == "mei-video")
            {
                // Streams raw RGB24 frames (top-down, w*h*3) to outp (use "-" for stdout).
                int step = args.Length >= 4 ? Math.Max(1, int.Parse(args[3])) : 1;
                byte[] data = File.ReadAllBytes(inp);
                using (var ms = new MemoryStream(data))
                using (var r = new BinaryReader(ms))
                {
                    MioInfoHeader unused;
                    long streamPos;
                    var info = ParseEriHeader(r, out unused, out streamPos);
                    if (info == null) throw new InvalidFormatException("No ImageInf in MEI");
                    ms.Position = streamPos;
                    long streamLen;
                    if (!FindSection(r, "Stream  ", out streamLen)) throw new InvalidFormatException("No Stream in MEI");
                    long streamEnd = ms.Position + streamLen;
                    int w = (int)info.Width, h = (int)info.Height;
                    byte[] keyFrame = null;
                    byte[] rgb = new byte[w * h * 3];
                    int frameIdx = 0, written = 0;
                    using (var outStream = (outp == "-") ? Console.OpenStandardOutput() : File.Create(outp))
                    {
                        while (ms.Position + 16 <= streamEnd)
                        {
                            string id = ReadTag(r);
                            long clen = r.ReadInt64();
                            long cpos = ms.Position;
                            if (id == "ImageFrm" || id == "DiffeFrm")
                            {
                                bool isDiff = (id == "DiffeFrm");
                                using (var sub = new MemoryStream(data, (int)cpos, (int)clen, false))
                                {
                                    var reader = new EriReader(sub, info, null, isDiff ? keyFrame : null);
                                    reader.DecodeImage();
                                    byte[] raw = reader.Data;
                                    if (!isDiff)
                                    {
                                        keyFrame = raw;
                                    }
                                    else
                                    {
                                        keyFrame = raw;
                                    }
                                    if (frameIdx % step == 0)
                                    {
                                        int stride = reader.Stride;
                                        int bpp = (reader.Format.Name == "Bgr24") ? 3 : 4;
                                        for (int y = 0; y < h; ++y)
                                        {
                                            int sy = y * stride;
                                            int dy = y * w * 3;
                                            for (int x = 0; x < w; ++x)
                                            {
                                                rgb[dy + x * 3 + 0] = raw[sy + x * bpp + 2];
                                                rgb[dy + x * 3 + 1] = raw[sy + x * bpp + 1];
                                                rgb[dy + x * 3 + 2] = raw[sy + x * bpp + 0];
                                            }
                                        }
                                        outStream.Write(rgb, 0, rgb.Length);
                                        written++;
                                    }
                                    frameIdx++;
                                }
                            }
                            ms.Position = cpos + clen;
                        }
                    }
                    Console.Error.WriteLine("MEI video {0}x{1}: decoded={2} written={3} (step={4})", w, h, frameIdx, written, step);
                }
                return 0;
            }
            if (mode == "eri")
            {
                int w, h; bool a;
                byte[] rgba = DecodeEriToRgba(File.ReadAllBytes(inp), out w, out h, out a);
                WritePam(outp, rgba, w, h);
                Console.WriteLine("ERI {0}x{1} alpha={2} -> {3}", w, h, a, outp);
                return 0;
            }
            if (mode == "mio")
            {
                MioInfoHeader info;
                byte[] pcm = DecodeMioToPcm(File.ReadAllBytes(inp), out info);
                WriteWav(outp, pcm, info.ChannelCount, info.SamplesPerSec, info.BitsPerSample);
                Console.WriteLine("MIO {0}ch {1}Hz {2}bit bytes={3} -> {4}", info.ChannelCount, info.SamplesPerSec, info.BitsPerSample, pcm.Length, outp);
                return 0;
            }
            if (mode == "eri-noa")
            {
                Directory.CreateDirectory(outp);
                var entries = ReadNoaEntries(inp);
                int ok = 0, fail = 0;
                using (var fs = File.OpenRead(inp))
                using (var r = new BinaryReader(fs))
                {
                    foreach (var e in entries)
                    {
                        if (!e.Item1.EndsWith(".eri", StringComparison.OrdinalIgnoreCase)) continue;
                        string stem = Path.GetFileNameWithoutExtension(e.Item1);
                        string dst = Path.Combine(outp, stem + ".pam");
                        try
                        {
                            int w, h; bool a;
                            byte[] raw = ReadNoaEntryBytes(fs, r, e.Item2, e.Item3);
                            byte[] rgba = DecodeEriToRgba(raw, out w, out h, out a);
                            WritePam(dst, rgba, w, h);
                            ok++;
                        }
                        catch (Exception ex)
                        {
                            fail++;
                            if (fail <= 10) Console.Error.WriteLine("FAIL " + e.Item1 + ": " + ex.Message);
                        }
                    }
                }
                Console.WriteLine("eri-noa done: ok={0} fail={1}", ok, fail);
                return fail == 0 ? 0 : 1;
            }
            if (mode == "mio-noa")
            {
                Directory.CreateDirectory(outp);
                var entries = ReadNoaEntries(inp);
                int ok = 0, fail = 0;
                using (var fs = File.OpenRead(inp))
                using (var r = new BinaryReader(fs))
                {
                    foreach (var e in entries)
                    {
                        if (!e.Item1.EndsWith(".mio", StringComparison.OrdinalIgnoreCase)) continue;
                        string stem = Path.GetFileNameWithoutExtension(e.Item1);
                        string dst = Path.Combine(outp, stem + ".wav");
                        try
                        {
                            MioInfoHeader info;
                            byte[] raw = ReadNoaEntryBytes(fs, r, e.Item2, e.Item3);
                            byte[] pcm = DecodeMioToPcm(raw, out info);
                            WriteWav(dst, pcm, info.ChannelCount, info.SamplesPerSec, info.BitsPerSample);
                            ok++;
                        }
                        catch (Exception ex)
                        {
                            fail++;
                            if (fail <= 10) Console.Error.WriteLine("FAIL " + e.Item1 + ": " + ex.Message);
                        }
                    }
                }
                Console.WriteLine("mio-noa done: ok={0} fail={1}", ok, fail);
                return fail == 0 ? 0 : 1;
            }
            Console.Error.WriteLine("Unknown mode: " + mode);
            return 2;
        }
        catch (Exception ex)
        {
            Console.Error.WriteLine(ex.ToString());
            return 1;
        }
    }
}
