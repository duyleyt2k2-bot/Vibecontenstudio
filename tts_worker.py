import asyncio
import sys
import edge_tts

async def main():
    if len(sys.argv) < 4:
        sys.stderr.write("Usage: tts_worker.py <voice> <rate> <output_mp3>\n")
        sys.exit(1)
    voice = sys.argv[1]
    rate = sys.argv[2]
    out_path = sys.argv[3]
    if hasattr(sys.stdin, "reconfigure"):
        sys.stdin.reconfigure(encoding="utf-8", errors="replace")
    text = sys.stdin.read().strip()
    if not text:
        sys.stderr.write("Empty text\n")
        sys.exit(1)
    communicate = edge_tts.Communicate(text=text, voice=voice, rate=rate)
    await communicate.save(out_path)

if __name__ == "__main__":
    asyncio.run(main())
