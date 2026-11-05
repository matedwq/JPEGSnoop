"""Real baseline-JPEG repair checks, requires Pillow and compiled repair CLI.

g++ -std=c++17 -O2 tests/JpegRepairCli.cpp source/JpegRepair.cpp \
    source/JpegIntegrity.cpp -o /tmp/jpeg_repair_cli_186
python3 tests/JpegRepairRealSmoke.py /tmp/jpeg_repair_cli_186

Tests image pixels using Pillow, independent of the structural-only Linux parser.
"""

import pathlib
import subprocess
import sys
import tempfile

from PIL import Image


def remove_dht(data: bytes) -> bytes:
    assert data.startswith(b"\xff\xd8")
    output = bytearray(data[:2])
    index = 2
    removed = 0
    while index < len(data):
        assert data[index] == 0xFF
        marker = data[index + 1]
        if marker == 0xDA:
            output.extend(data[index:])
            break
        size = (data[index + 2] << 8) | data[index + 3]
        assert size >= 2
        if marker != 0xC4:
            output.extend(data[index : index + size + 2])
        else:
            removed += 1
        index += size + 2
    assert removed > 0
    return bytes(output)


def run_repair(cli: str, input_file: pathlib.Path, stem: pathlib.Path):
    result = subprocess.run(
        [cli, str(input_file), str(stem)],
        check=True,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    output = next((line[6:] for line in result.stdout.splitlines()
                   if line.startswith("saved=")), None)
    assert output, result.stdout
    return pathlib.Path(output), result.stdout


def main(cli: str) -> None:
    with tempfile.TemporaryDirectory(prefix="jpegsnoop_real_repair_") as directory:
        root = pathlib.Path(directory)
        photo = Image.new("RGB", (93, 71))
        pixels = photo.load()
        for y in range(71):
            for x in range(93):
                pixels[x, y] = ((x * 3 + y * 2) % 256,
                                (x * 11 + y * 5) % 256, (x + 19 * y) % 256)
        original = root / "original.jpg"
        photo.save(original, "JPEG", quality=91, subsampling=0, progressive=False)
        original_bytes = original.read_bytes()
        assert original_bytes.endswith(b"\xff\xd9")
        with Image.open(original) as image:
            expected = image.convert("RGB").tobytes()

        cases = {
            "missing_eoi": original_bytes[:-2],
            "missing_dht": remove_dht(original_bytes),
            "missing_both": remove_dht(original_bytes)[:-2],
        }
        for label, content in cases.items():
            damaged = root / (label + ".jpg")
            damaged.write_bytes(content)
            stem = root / (label + ".recovered.export")
            recovered, message = run_repair(cli, damaged, stem)
            assert recovered.exists(), message
            with Image.open(recovered) as image:
                assert image.convert("RGB").tobytes() == expected, label
            assert damaged.read_bytes() == content, "original was modified"
            previous = recovered.read_bytes()
            second, _ = run_repair(cli, damaged, stem)
            assert second != recovered, "collision or overwrite"
            assert recovered.read_bytes() == previous, "prior result changed"
            print(label, message.splitlines()[0], "decoded pixels identical")
        assert original.read_bytes() == original_bytes
        print("Real JPEG repair, image verification and no-overwrite tests passed")


if __name__ == "__main__":
    main(sys.argv[1])
