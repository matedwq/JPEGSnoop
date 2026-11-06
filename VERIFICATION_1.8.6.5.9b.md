# Проверка JPEGsnoop 1.8.6.5.9b

Итог: **66 PASS, 0 FAIL**, одна дополнительная проверка не выполнена из-за неподготовленной Windows-библиотеки. Проверены Linux x86-64, g++ C++17/O2, Python 3.12.14, Pillow 13.0.0; дополнительно общий код 11 production-модулей проверен в C++14 с -pedantic-errors.

- 15 исполняемых C++ smoke/regression tests, включая exact AVX2 parity, safe publication/reuse/races и фактический полный проход sparse-файла >4 GiB.
- 25 Python runtime/regression tests, включая четыре компилируемых с UBSan shim-теста фактических тел legacy/MFC/Win32 helper-функций.
- 25 проверок связей и политик по исходникам. Это проверки текста/порядка вызовов, не запуск Windows GUI.
- 1 проверка совместимости общего кода с C++14.

Fresh full suite собрала 36 исполняемых файлов. После нее завершились окончательный PNG fallback на старых границах размера и уточнения нативных Doc/Core helper-функций. Четыре затронутых PNG executable пересобраны. Все связанные PNG/range/index/baseline/report проверки повторно прошли; затем повторно прошли четыре нативных shim-регрессии и 25 проверок исходников. Четыре прежних source-level проверки были осмысленно обновлены: optional JPEG report, сканирование всех TXT, legacy >4 GiB, transactional legacy export. Первая полная история с этими устаревшими assert-сбоями сохранена отдельно; конечный журнал не маскирует ее.

`NoLossBaselineRegression.py` сравнила замороженные исходные CLI с исправленными: **21 сценарий, 7 семейств, 28 оригинальных результатов**, все в диапазоне 2048 B..200 MiB. Сохранены точные bytes/hash и кратности по source_id/source_offset/engine/variant. Проверены одинаковые копии внутри одного входа, одинаковые hashes в разных входах, граница блока 1 MiB. Allowances не применялись. Это проверка данного корпуса полезных оригиналов, а не математическое доказательство полноты произвольного поврежденного носителя. Отдельные targeted tests проверяют новые находки и разрешенное exact JP2/J2K reuse.

Файлы доказательств: `test_results_final.json` (команды, результаты, SHA256 исходников и история целевых повторов), `no_loss_comparison.json` (все source/offset/hash records), `test_results_first_full_run.json` (первоначальный полный запуск), `png_target_passes.json` (12 наблюденных PASS после PNG пересборки). В одном промежуточном target-запуске все проверки прошли, после чего snapshot guard обнаружил параллельные изменения нативных исходников; итог сформирован только после соответствующих повторных проверок и стабильного snapshot.

Команда воспроизведения из исправленного source tree:

```sh
python tests/Run_Portable_Regression.py --build-dir /tmp/jpeg59b-tests --baseline-bin /path/to/frozen-reference-clis
```

Windows regression runner дополнен реальными JPEG integrity/repair/recovery, PNG/Extra/RAW/HEIF recall, large-input, safe-export и optional historical-baseline проверками. Для native сборки необходимы Windows + Visual Studio 2022 C++/MFC x64; в данной Debian-среде нет cl/msbuild/MFC, Wine или PowerShell. Windows EXE не собран, Win32 ABI/GUI/Batch/WIC runtime и PowerShell comparator здесь не проверены. Portable shims не заменяют эту нативную проверку.

Единственная NOT_RUN_PREREQUISITE: `WebpBatchWiringSmoke.py` требует распакованный `third_party/libwebp/lib/libwebp.lib`; source archive содержит `.lib.gz`. Windows CI предварительно запускает `Restore_WebP.ps1`. Linux WebP runtime собран без bundled Windows decoder и проверяет соответствующий переносимый путь.

Comparator сохраняет строгую кратность по умолчанию. `-AllowAdditionalExports` разрешает только добавления; `-AllowExactJpeg2000Duplicates` (alias `-AllowExactJp2Duplicates`) отдельно разрешает сокращение только одинаковых JP2/J2K hash/length групп при сохранении хотя бы одного результата. Не исчезают все копии или distinct bytes. Paired UTF-8 provenance CSV добавляют обязательную проверку каждого source/offset, включая несколько ссылок на один reused JPEG 2000 файл. Windows comparator и его расширенный smoke подготовлены, но здесь не исполнялись.
