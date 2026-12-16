# Prospective Windows evaluation: DICOM sorted keys

**Статус: только план. Реализация workflow/controller, публикация и Windows-запуски не выполнены.**

Предлагается одна оценка новой реализации на AMD64 и ARM64 с настоящей MSVC
Release `/GL` + `/LTCG` цепочкой R5. Windows-вариант B ещё нигде не запускался.
Локальный GCC эксперимент завершился `INCONCLUSIVE_LOCAL_CONTROL_SPREAD`;
его исходные данные и verdict остаются неизменными. Этот план не назначает
повторный локальный benchmark и не разрешает интеграцию B в продукт.

## 1. Что именно проверяется

Новый B меняет только способ чтения ключей в `FindTag`: постоянный массив
3730 `uint32` ключей заменяет цепочку order → tag → сборка ключа. Все строки
tags/UID, physical order, существующий uint16 order, lower-bound loop и
output-on-miss сохраняются. Положительная локальная parity проверила 7988
запросов и полный wire, но не доказывает MSVC code generation или Windows
performance. Поэтому target-platform проверка содержит новое существенное
наблюдение; это не повтор прежнего A до желаемого результата.

Старый x64 R5 результат run 49807169918 остаётся `REVIEW`: отношение
1.0511039878949568 превышает исходный предел 1.05. Новый scoped результат
никогда не заменяет эту запись и не поступает в final aggregator как release
qualification. После возможного adoption понадобится новая полная
same-source квалификация состава продукта.

## 2. Три явно различающиеся роли

| Роль | Что запускается | Зачем |
|---|---|---|
| H | Неизменённый retained `LegacyForensic.exe`, pin `a3b71686340c479512bf4e1a47ba5fc873fcc6d7`, artifact run 49722133918 | Настоящий исторический reference исходного DICOM gate |
| A | Native production из commit `94077311ba485d235407f681093cbe6f2c3679c4` | Контроль текущей реализации на том же toolchain/host, что и B |
| B | Тот же production source плюс ровно три уже проверенных DICOM файла | Новая реализация sorted keys |

A не подменяет H в исходном gate. Сохраняются оба отдельных сравнения:
**B/H в прежнем gate** и **B/A в новом balanced эксперименте**.

Точное H соответствует reference, уже проверенному в R5:

| Архитектура | Размер H | SHA256 H |
|---|---:|---|
| x64 | 4769792 | `c06677b5f6ed5550f901c172a9cfb4ef6e531877a71a51ba792289042b9b55c7` |
| ARM64 | 5563904 | `743fbc42990d74e116f862bdedc7bbb151b57a9f38fb604943ccddaef7675fac` |

Никакого поиска «подходящего» historical artifact, альтернативного reference
или автоматического rebuild H при несовпадении SHA. Недоступный/неверный
reference блокирует эксперимент.

## 3. Исходники, build policy и размер

Production delta фиксируется существующим `production.patch`:
53301 байт, SHA256
`eaeb01007f8ef880f1382c7dbad9b85ea32b3c54af0c3a8625a492e3a72be2b9`.

| B production file | SHA256 |
|---|---|
| `source/native_forensic/DicomDecoder.cpp` | `b98727ef60c9ad4212af4c633edab9ceb4dd6ffe727c7ea5b51b17a5251174a7` |
| `source/native_forensic/DicomDecoder.h` | `ac9103482f5222efc8467ab2c172969d41e192a7c3b32f259e7433f8c8eca967` |
| `source/native_forensic/DicomTags.cpp` | `33b2adc72e70f77e88342971d4169e9f29bd50c4ea7ed2df413e4fbaed75e098` |

Для обоих timed EXE используется целиком неизменённый
`tests/NativeR5TablesCli.cpp` из 940 (11193 байт, SHA256
`c94fa1b76b4524d85f50ef1cee50fc4b8b640746a64336e546df7de7835f8513`).
По согласованному уточнению исходного плана query overlay никогда не
компилируется в timed target: при `/GL` даже добавление отдельной функции
в общий translation unit могло бы изменить оптимизацию.

Frozen `NativeR5TablesCli.overlay.cpp` (12491 байт, SHA256
`84668493462eca0220ac590142cbbb27b3b40c5c6aefccf9a6e21cf39a0e69a2`)
копируется в `tests/DicomKeysQuery.cpp` каждой private source tree. Отдельный
untimed target `DicomKeysQuery` связывается с тем же actual forensic archive.
SHA archive фиксируется до и после timed link и до и после query link;
timed EXE также не должен измениться после query link. Таким образом,
7988 дополнительных ответов относятся к той же production library, а
таймер вызывается только из прежнего caller. Его 100 sweeps × 3730 hits,
constructed owner до таймера, сериализация после таймера и checksum
сохраняются. Нового длинного C++ timing mode нет.

На каждой архитектуре A и B строятся последовательно в одном job, одним
MSVC/SDK и через существующий `tests/native_r5/CMakeLists.txt` target
`NativeR5TablesCli`. Отдельные настоящие translation units и forensic archive
сохраняются, **но IPO не отключается**. Флаги следуют действующей R5 policy:
`/O2 /GL /Gy /Gw`, x64 `/Os`, caller `/UNDEBUG`, link `/LTCG` и правильный
`/machine`. Никаких `/GL-`, `/LTCG:OFF`, `/Ot`, PGO или дополнительных
microarchitecture switches. Точный compile/link набор сохраняется и
сравнивается после исключения только путей A/B.

Применяется существующая `table_build_evidence()` проверка actual executed
commands. Сохраняются actual compiler/linker/SDK версии, OS, CPU, compile
commands, build logs, все EXE/archive hashes и размеры. По PE проверяется
правильная архитектура. Полный literal packed-key payload должен находиться
в read-only PE data B; совпадение bytes и RVA/section фиксируются. Размер EXE
и section growth показывается фактически: нельзя обещать, что файл вырастет
ровно на 14920 байт при наличии alignment/LTCG effects.

Второй no-LTO comparator не нужен: механистическая separate-TU/no-LTO
проверка уже выполнена локально, а Windows вопрос относится к настоящей
Release цепочке. Это не означает, что локальный GCC timing квалифицирует
Windows.

## 4. Semantics и immutable inputs до измерений

Для A и B один раз выполняются полный wire, unchanged missing-tag/UID mode
и общий untimed query mode. Обязательны:

- 3730 tags и 38 UID; полный wire 272970 байт, SHA256
  `000e8ebace93d54a759c42aa82c5737f79d773129e22ed798c1825f44489934c`.
- Все 7988 frozen queries: 3730 hits, 4258 misses, включая 20 out-of-range.
  Индексы сравниваются с независимым expected map из retained wire; каждый
  miss оставляет `0xdeadbeef`.
- `queries.txt`: 66435 байт, SHA256
  `9792e5e80d632c91a57392125be235c7bdcb6941021a44415ecca2a13ddb336f`.
- `expected-queries.json`: 370451 байт, SHA256
  `12256194053324998ad732dfc7796018b1fc6c6d908534d5b3973c41a5a8e4b5`.
- Full source inventories A/B различаются ровно в трёх production paths;
  общий caller, CMake, остальные source bytes и restored dependencies равны.
  Inputs, EXE и source manifests проверяются до и после измерений.

Любое нарушение semantics/source/binary binding останавливает timing и
оставляет partial evidence. Нет исключений для отдельных query rows,
Unicode строк, типов или архитектур.

## 5. Исходный короткий gate — отдельно и без изменения

Запускается прежний byte-identical `DicomTableParity.py` с **H reference и B
candidate**. Его порядок, один warmup + шесть scored samples на роль,
373000 lookup/sample, median ratio и порог `<=1.05` не меняются.

Для сохранения удаляемых самим старым driver timing files допустим только
заранее проверенный read-only observer вокруг завершённых
`subprocess.run`: после возврата дочернего процесса он копирует actual
stdout/stderr/return code и output bytes перед возвратом в старый driver.
Он не меняет argv, timeout, порядок, return object, clocks или вычисление
gate. Копирование происходит после внутреннего измеренного интервала. SHA
старого Python driver проверяется до/после; observer является явно
объявленной частью нового test-only controller и требует review до запуска.
Подмена ограничена полем `subprocess` одного private imported module:
namespace proxy содержит только `run` forwarder. Global stdlib module,
`sys.argv`, настоящий `CompletedProcess` и исключения не подменяются.

Original comparison report и exit status сохраняются как получены.
`REVIEW` по ratio никогда не заменяется результатом длинного comparator.
Если original gate дошёл до корректного comparison report, его timing
`REVIEW` не отменяет заранее назначенный balanced cohort: оба наблюдения
сохраняются. Семантический, source или execution failure до корректного
comparison блокирует дальнейшее измерение.

## 6. Одна заранее выбранная единица balanced observation

**Фиксируется 200 fresh complete processes на observation.** Каждый
исполняет прежний `--dicom-time`; observation — сумма 200 внутренних
elapsed values. Отдельно сохраняются все process/outer durations, но они
не подменяют метрику. Нет нового C++ loop, вырезанной копии FindTag,
runtime-generated lookup или замены настоящего decoder.

Выбор 200 основан только на уже известных **A940 native**, а не H и не
неизвестных Windows B результатах:

| A940, run 49807169918 | Median одного 100-sweep процесса | Ожидаемая сумма 200 при той же latency |
|---|---:|---:|
| x64 native | 0.01319845 s | 2.63969 s |
| ARM64 native | 0.01245675 s | 2.49135 s |

Проспективная цель — около двух секунд полезной timed работы на
observation. `ceil(2 / min(A medians)) = 161`; единственное заранее
выбранное округление вверх до сотни даёт **200**. Это оценка объёма, а не
обещание actual duration или valid controls. Новая B может выполняться
быстрее; измеренное время не используется для изменения числа повторов.

Полный фиксированный порядок на **каждой** архитектуре:

1. Один warmup block `B A A B`, 200 процессов в каждой из четырёх observations.
2. Восемь scored blocks: чётные `A B B A`, нечётные `B A A B`, те же 200.

Итого 36 observations, **7200 процессов** (800 warmup + 6400 scored),
**2685600000 lookups** balanced cohort на архитектуру. Исходный gate добавляет
14 timed процессов; полный запланированный набор с untimed A/B parity —
7223 actual EXE invocations на архитектуру. Toolchain/build commands в это
число не включаются.

Это один заранее выбранный объём. Нет ступеней 64/128/200, автоматического
увеличения, дополнительных confirmation cases, исключения выбросов,
прекращения после удачного промежуточного результата или второго attempt.
Для нового balanced cohort задаются 10 s на один child и 1800 s на всю
фазу; предел включает все 7200 процессов. Старые driver timeouts не
меняются. После timeout остаётся FAIL/PARTIAL; счётчики и deadlines не
увеличиваются.

200 полных процессов выбраны вместо одного нового длинного C++ mode,
чтобы сохранить timing body, actual owner lifecycle и его compile context
общими с существующим gate. Цена — несколько тысяч коротких запусков;
это заранее ограниченная стоимость, не поиск удобной выборки.

## 7. Analysis и outcome

Повторно используется неизменённая eight-block `plan()/analyze()` из
`NativeApplicationTiming.py` на pinned 940. На восьми scored blocks
вычисляются:

- ratio median(B observations) / median(A observations);
- median из восьми balanced block ratios;
- direction-independent median repeat spread каждой роли.

Balanced nonregression требует обоих ratios `<=1.05` и обоих controls
`<=1.05`. Как и в существующем анализе, каждый individual block сохраняется;
его нельзя выкинуть или заменить. Lower ratios показываются численно,
без обещания общего ускорения продукта и без отдельного неоговорённого
statistical significance test.

| Наблюдение | Scoped outcome |
|---|---|
| Семантика, SHA/flags/architecture, child execution или completeness нарушены | `FAIL` |
| Original H/B gate возвращает REVIEW | Его REVIEW остаётся блокирующим |
| Любой A/A или B/B control >1.05 | `INCONCLUSIVE_TARGET_CONTROL_SPREAD` |
| Balanced aggregate slowdown >1.05 | `REVIEW_TARGET_SLOWDOWN` |
| Все обязательные проверки проходят на обеих архитектурах | `PASS_SCOPED_WINDOWS_DICOM_NONREGRESSION`, всё равно `release_ready=false` |

Original gate и balanced verdict показываются отдельно даже при нескольких
одновременных нарушениях. Хороший cross replay не превращает REVIEW в PASS.
Сравнения latency между разными CPU/архитектурами или старым и новым host
не используются для causal вывода.

Nonregression PASS сам по себе не означает полезность увеличения файла.
На каждой архитектуре, где actual timed PE B больше A, отдельная eligibility
требует **оба** B/A aggregate ratios строго меньше 1 и оба repeat controls
PASS. При равенстве хотя бы одного ratio единице либо control failure
новая таблица остаётся экспериментом. Даже положительный
`eligible_for_adoption_review` требует решения root и fresh qualification;
`production_adoption` и `release_ready` всегда false.

## 8. Publication scope и evidence

Планируемая ветка — отдельная evaluation branch, не `P7_Final_Candidate`.
Чтобы push не запустил незапрошенный ownership workflow по
`source/native_forensic/**`, предлагается публиковать **только scoped
test/support, точный production patch и frozen manifest**, затем получать
private A/B source trees из 940 внутри job. Actual production paths этой
evaluation branch не меняются. B объявляется как `base940 + exact3filepatch`,
а не выдаётся за qualified HEAD продукта. Существующие workflows/gates
не редактируются и не отключаются.

Один новый push workflow на фиксированной ветке
`R5_Dicom_Keys_Target_Evaluation`, две native lanes на действующих R5 runner
семействах (`windows-2025-vs2026`, `windows-11-arm`) и read-only cross replay.
Никаких user inputs для repeats, thresholds или выбора одной успешной
архитектуры. Протокол допускает только attempt 1; повторная попытка
не является частью этого эксперимента. До timing все сборки/restore/архивация
на данном runner закончены. Power plan, affinity, priority, security settings
и другие параметры машины не меняются.

Каждый report связывает controller commit, source940/tree, exact patch и
A/B source inventories, architecture, workflow run/attempt и actual binary
hashes. Original H pin/SHA остаются отдельными. Сохраняются все warmup/scored
raw durations/checksums/outputs/exit codes, source/input before-after hashes,
полные build/PE proofs и старые результаты. Collector fail-closed требует
все 7223 запланированные invocations, порядок/счётчики, полный raw inventory
и точное воспроизведение analysis на Linux. При раннем отказе сохраняются
все существующие данные, но completeness никогда не объявляется PASS.

Из исходного Windows R5, локального INCONCLUSIVE или нового scoped результата
ничего не удаляется. Ни один положительный результат этого эксперимента
сам по себе не закрывает final R5/ownership/P6/P7.

## Основания плана

- Source 940: `tests/NativeR5TablesCli.cpp`, `tests/DicomTableParity.py`,
  `tests/NativeR5ModuleQualification.py::table_build_evidence/run_tables`,
  `tests/native_r5/CMakeLists.txt`, `source/native_runtime/CMakeLists.txt`.
- Source 940: `.github/workflows/native-r5-module-qualification.yml` задаёт
  actual `/GL`/`/LTCG` сборку и retained H run49722133918.
- `final-ci-evidence/49807169918/r5/binary-links.json` и обе
  `evidence/tables/dicom/comparison.json` связывают H/A identities и исходные
  median values.
- `dicom-key-experiment-v2/execution/result-summary.json`, SHA256
  `5bffaa68d459efc8cbb7afd5abd66c54ed08c7b8ebea9f6bb3fd690b7cdb256e`,
  сохраняет весь локальный INCONCLUSIVE и ссылки на raw/replay.

## Реализация до первого Windows запуска

Support-only controller находится в `tests/DicomKeysWindows.py`, отдельный
original-driver entry — `tests/dicom_keys/ObserveOriginal.py`, отдельный
query target — `tests/dicom_keys/query/CMakeLists.txt`. Существующие driver,
production, workflow и CMake files не меняются. `freeze.json` связывает все
новые support bytes и baseline dependencies без циклического self-hash;
actual controller commit/tree дополнительно фиксируется каждым native job.

`prepare` проверяет точные API artifact IDs, SHA/size и все ZIP CRC ещё до
сборок и timing. Старые archive/report bytes сохраняются. Оба private source
снимка остаются целиком в evidence, отличаются только тремя production
файлами и получают одинаковые restored libraries. ARM restoration build
лежит отдельно в `dependencies/`: только эти intermediate files исключены
из artifact и seal, сами восстановленные `.lib` есть в обоих снимках.
Actual archives, EXE, compile/link logs, все raw и sealed inventory
сохраняются без исключений.

`native` последовательно выполняет preparation/build, шесть untimed calls,
семнадцать original calls и fixed balanced cohort. Он никогда не заменяет
существующую output directory. Linux `compare` требует exact same
controller commit/run/attempt, воспроизводит wire/query/flags/PE/archive,
каждый raw argv/return/checksum, обе формулы analysis и все counts.
Workflow дополнительно требует success обеих настоящих native jobs;
успешный разбор файла не заменяет их исходные результаты.

`DicomKeysWindowsPreflight.py` проверяет только controller: actual patch
application, 7988 frozen expected answers, synthetic completeness/negative
vectors и faithful transport настоящего Python child exit7. Это не Windows
product, не timing experiment и не runtime qualification. Первый запуск
описан ниже; до его publication Windows execution не выполнялся.

## Первый Windows запуск и исправление controller

Run [49831797618](https://github.com/matedwq/JPEGSnoop/actions/runs/49831797618),
attempt1, controller `185d30c22db976b1b0565c119bc9cbc7f556ee11`, tree
`375bda8ed703f6910474d7718347f7ae6f75510e`, завершился **FAIL на обеих
архитектурах**. Linux replay также сохранил BLOCKED. Это исходный результат,
который не заменяется новым controller revision.

Обе actual MSVC A/B libraries и отдельные query EXE построились. Сохранённые
источники, полностью прежний timed caller, `/GL`/`/LTCG`, все archive hashes
до/после link и read-only payload14920B независимо проверены. Затем
controller остановился на `Different timed compiler policy`: его простая
замена абсолютного work-prefix не учла CMake output path
`/FoCMakeFiles\NativeR5TablesCli.dir\D_\a\_temp\...\work\A|B\source\tests\NativeR5TablesCli.cpp.obj`.
Единственное оставшееся различие команд — буква роли внутри этого object
path. Флаги и compiler path совпадают. Обе forensic compile команды уже
совпадали при прежнем правиле.

**Product semantic calls0, original timing calls0, balanced timing calls0.**
Отсутствие всех трёх execution folders подтверждено sealed inventories;
отказ произошёл внутри `build` до вызова `untimed`. MSVC runtime parity,
производительность и adoption eligibility не установлены.

| Retained artifact | ID | ZIP bytes | SHA256 |
|---|---:|---:|---|
| x64 |17013959911 |98427589 |`c09ad843dd456014c66619f240f8f1c1b4cf087458a451d8dfabb5c88ba73f90` |
| ARM64 |17017325862 |97869158 |`d49af07c3e261d31f68e35bbabf73fd258aa23e3aeb18c411db05ab369cdf581` |
| Linux replay |17015178498 |646 |`99cb999c1e525420c8c51f5f5affd7fa678fb5014ef99cb6b365cf6226279a9f` |

Все ZIP CRC и каждый1922/1924 sealed member SHA/size проверены. Независимый
`independent-failure-summary.json` имеет6225B, SHA256
`91fbeb3210a0a498d4dab6021f6ad624ca563706e7a84ce9be7144f08136b068`.

Scoped controller correction вводит один общий validator для native и
Linux replay. Он требует ровно один `/Fo`, проверяет declared и executed
command inputs, связывает `/Fo` с `compile_commands.output` и с literal
source/target-owned object path. Только после этого заменяется proven
encoded per-role prefix. `/Fo`, target suffix, quotes и полные raw commands
сохраняются. Абсолютный work-prefix может заменяться только внутри
проверенных source/include operands; compiler path и другие option values
не нормализуются.

Declared A/B и actual executed A/B commands сравниваются отдельно. Из
actual удаляется только проверенный Ninja progress prefix `[n/total]`, где
`1 <= n <= total`; `/showIncludes`, все compiler/optimization options и их
порядок остаются сравниваемыми. Это закрывает конкретный review gap первой
версии draft: одних проверок required actual flags недостаточно, поскольку
дополнительный actual `/O1` или другой compiler мог не менять declared
command. Executed-only изменения теперь имеют отдельные negative guards.

Fixture `retained-compiler-commands-49831797618.json` содержит literal12
compiler entries обеих ролей/архитектур из verified ZIP, с artifact/report
identities. Portable guards принимают их и обычные quoted/backslash forms,
отвергают изменённые optimization/compiler/input/output, object вне target,
duplicate `/Fo` и попытку скрыть compiler либо иной flag value под role
prefix. Это разбор уже полученных строк, не запуск EXE и не новый timing.

Production patch, оба caller sources, queries/wire,17 original calls,
200×36 balanced объём,1800s bound,5% thresholds и eligibility правило не
меняются. Новый controller revision требует отдельного review/publication;
до него новых Windows запусков нет. Первый FAIL, прежний R5 REVIEW и
локальный INCONCLUSIVE остаются неизменными.
