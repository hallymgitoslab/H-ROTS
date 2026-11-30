# 동일 HTML 입력으로 6가지 전처리 표현 비교 (원본 코드 변경 없음)

## 실행

`table_Preprocessor` 저장소 루트에서 실행:

```bash
# Termux/Debian: 이미 설치했으면 다시 설치할 필요 없음
python3 -m pip install --user --break-system-packages table2rules html-table-takeout

python3 tests/complexity_probe/compare_all_formats.py \
  --module html_table.py \
  --show C01,C02,C03,C04,C05,X01,X03,X05,X07 \
  --skip-htmlrag-clean
```

최초 13개 사례(26문항) + 새로운 8개 사례(16문항) = **21개 테이블·42개 QA**.

- `comparison_all_formats.jsonl`: 전체 비교 출력 (표별 1줄 JSON)
- `comparison_all_formats.md`: 육안 검토용 전처리 출력 전체
- 터미널: 각 방식 실행 성공/스킵/실패 및 선택 사례의 요약

옵션: `--show all`, `--show none`, `--out-prefix my_trial`.

## 비교 대상

| 실험 이름 | 실행 방식 | 제한 사항 |
| --- | --- | --- |
| `ours_hierarchical` | `html_table.py`의 실제 `process_html_table_be` + `json_to_multiline_text` | 원본 그대로 사용, 버그 수정 없음 |
| `ours_json` | 같은 파싱 결과의 `json.dumps` | 파서 효과와 출력 포맷 효과 분리 |
| `takeout_csv` | `html-table-takeout.parse_html(...)[].to_csv()` | 병합 셀 확장, 중첩은 셀 안에 텍스트로 나타날 수 있음 |
| `json_flat_records` | Takeout CSV를 일반적인 첫 행 헤더 기반 JSON 레코드로 변환 | 원래 데이터가 키-값 테이블이면 열 이름을 `COL_0`으로 지정 |
| `takeout_tree_json` | Takeout의 `TRef` 및 `TCell`/`TRow`를 JSON 구조로 직렬화 | **중첩 구조를 실제로 보존**하는 강한 비교 기준; RAG 의미 경로 자체는 아님 |
| `table2rules` | 실제 설치된 table2rules의 `process_tables_with_stats()` | `rules`와 `flat` 등의 처리 모드도 기록 |
| `htmlrag_clean_only` | `htmlrag.clean_html()`의 실제 출력 | **FULL HtmlRAG가 아님**. 공개 패키지는 프루닝에서 모델·토크나이저가 필요할 수 있음 |
| `htmlrag_full_external` | 외부에서 실제 HtmlRAG 전체 파이프라인을 실행한 결과를 주입 | 데이터를 제공하지 않으면 `skipped` |
| `raw_html` | 원본 HTML | HTMLRAG로 표기하거나 계산하지 않음 |

`htmlrag_clean_only`를 실행하려면 공식 `htmlrag` 패키지를 별도로 설치하고 `--skip-htmlrag-clean`을 제거합니다. 패키지 의존성이 상당하므로 모바일 환경에서는 먼저 이를 생략하는 것이 권장됩니다. **정식 HtmlRAG 전체 성능 비교는 기존 HtmlRAG 파이프라인에서 얻은 데이터를 주입해야 합니다.**

```bash
python3 tests/complexity_probe/compare_all_formats.py \
  --module html_table.py --skip-htmlrag-clean \
  --htmlrag-results my_real_htmlrag_results.jsonl
```

외부 결과 JSONL의 각 줄: `{"table_id":"C02", "output":"실제 HtmlRAG 전체 파이프라인에서 생성한 결과"}`. 동일 HTML 입력과 동일 RAG 예산을 유지해야 합니다. 이 프로그램은 **QA 모델을 실행하지 않습니다**.

## 공정한 해석

- 출력 길이(chars, UTF-8 bytes)와 실행 성공 여부는 측정하지만 **정답률/구조 복원율이 아닙니다**.
- 직접 JSON에 담은 Takeout의 TRef 객체는 내부 테이블 연결을 보존합니다. 이를 무시하고 Takeout이 중첩 테이블을 못 한다고 주장하면 안 됩니다.
- 현재 알고리즘은 C04(다중 tbody)에서 누락이 실측되었고, C05에서 원문 순서가 바뀌는 문제가 있었습니다.
- 변환 후 RAG 정확도를 검증하려면 **동일 질문·임베딩·청킹·LLM·토큰 예산**으로 별도 실험이 필요합니다.
- 커스텀 사례는 사용자가 정의한 테스트입니다. 대표성이 있는 전체 웹 테이블 빈도 통계나 SOTA 증명은 아닙니다.

## License

본 저장소의 H-ROTS 자체 소프트웨어 및 자체 작성 문서는 [Apache License 2.0](../../LICENSE) (SPDX: Apache-2.0)에 따라 배포됩니다. 외부 데이터셋, 원본 테이블, 제3자 자료 및 의존성에는 각각의 원래 라이선스와 이용·재배포 조건이 적용되며, 이 라이선스는 해당 자료에 대한 추가 권리를 부여하지 않습니다. 자세한 데이터 권리 안내는 [dataset/README.md](../../dataset/README.md)를 참조하세요.

## 지원 및 사사

본 과제(결과물)는 2026년도 교육부 및 강원특별자치도의 재원으로 강원앵커센터의 지원을 받아 수행된 지역성장 인재양성체계(앵커) 글로컬대학 30의 결과입니다.(2026-ANCHOR-10-009)
