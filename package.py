"""Создаёт release/ThreadGenerator-<version>-windows.zip из dist/ThreadGenerator.exe.

Это отдельное окно (болты, гайки, шпильки и метчики в STL, экспорт 3MF с восстановлением
и резьба на грани через канал управления SolidCraft). Плагин SolidCraft собирается
отдельно, с помощью plugin/build.sh, в release/thread-generator-<version>.zip.
"""
import os
import zipfile

import threadgen

HERE = os.path.dirname(os.path.abspath(__file__))
FILES = ["dist/ThreadGenerator.exe", "README.md", "LICENSE"]


def main():
    os.chdir(HERE)
    os.makedirs("release", exist_ok=True)
    name = f"release/ThreadGenerator-{threadgen.__version__}-windows.zip"
    with zipfile.ZipFile(name, "w", zipfile.ZIP_DEFLATED) as z:
        for f in FILES:
            z.write(f, f"ThreadGenerator/{os.path.basename(f)}")
    print(name)


if __name__ == "__main__":
    main()
