# HTML Table Text Preprocessor

> **GuideRAG 확장판 동기화 (2026-11-23)**  
> 이 저장소의 `html_table.py`는 [GuideRAG의 확장 전처리기](https://github.com/choowolms/guide_rag/blob/main/modules/agent_speed/tools/external_extract_main_content/html_table.py)에서 가져온 버전입니다. 기존의 3가지 시나리오 외에 중첩 테이블의 직접 자식 재귀 처리, 중간 헤더/섹션 변경 처리, 부모 경로를 누적하는 full-path Key-Value 출력 기능을 포함합니다. 원본 GuideRAG 코드는 그대로 유지됩니다.

**중첩 테이블 출력 예**

```text
학생정보:
    학생정보.이름: 홍길동
    학생정보.성적:
        학생정보.성적.수학: 95
```

**사용:** `process_html_table_be(html)`로 첫 테이블의 중간 자료구조를 얻고, `json_to_multiline_text(json.dumps(rows, ensure_ascii=False))`로 전체 Key 경로 텍스트를 생성합니다. `html_table_to_multiline_text(html)`와 `html_tables_to_markdown_text(html)`도 제공하며, 후자는 문서 내 최상위 테이블들을 각각 처리합니다.

**API:** `POST /preprocess-table`은 기존의 `ok`, `row_count`, `data` 응답 구조를 유지하면서 `data`에 full-path 출력을 반환합니다.

**회귀 테스트:** `pip install beautifulsoup4 fastapi pydantic` 후 `python -m unittest discover -s tests -v`

---

HTML `<table>` 구조를 파싱한 뒤, 사람이 읽기 좋은 멀티라인 텍스트로 변환하는 Python 기반 테이블 전처리 유틸리티입니다.

복잡한 HTML 테이블에서 자주 등장하는 `rowspan`, `colspan`, `<thead>`, `<tbody>`, `<th>`, 중첩 테이블 등을 처리하고, 최종적으로 LLM 입력이나 텍스트 기반 데이터 처리에 적합한 형태로 변환하는 것을 목표로 합니다.

## 소개

웹페이지에서 추출한 HTML 테이블은 단순한 행과 열 구조처럼 보이지만, 실제로는 다양한 비정형 구조를 포함하는 경우가 많습니다.

예를 들어 다음과 같은 케이스가 자주 등장합니다.

- 여러 줄로 구성된 `<thead>`
- `rowspan`, `colspan`이 섞인 병합 셀
- `<th>`와 `<td>`가 혼합된 key-value 형태 테이블
- `<thead>` 없이 `<tbody>` 또는 `<tr>`만 존재하는 테이블
- `<td>`가 key-value 쌍으로 나열된 정보 테이블
- 셀 내부에 또 다른 `<table>`이 들어있는 중첩 테이블
- `<br>`, `<li>`, `<span>`, `<div>` 등 불필요한 HTML 태그가 섞인 텍스트

이 프로젝트는 이러한 HTML 테이블을 먼저 Python의 중간 구조로 파싱한 뒤, 최종적으로 사람이 읽기 쉬운 텍스트로 변환합니다.

최종 출력은 JSON 객체가 아니라 다음과 같은 멀티라인 텍스트입니다.

```text
이름: 홍길동
학번: 20240001
```

## 처리 흐름

이 프로젝트의 전체 처리 흐름은 다음과 같습니다.

```text
HTML Table
   ↓
process_html_table_be()
   ↓
Python list/dict 중간 구조
   ↓
json.dumps(..., ensure_ascii=False)
   ↓
JSON 문자열
   ↓
json_to_multiline_text()
   ↓
최종 멀티라인 텍스트
```

`process_html_table_be()`는 HTML 테이블을 분석하기 위한 중간 구조를 생성합니다.

`json_to_multiline_text()`는 직렬화된 JSON 문자열을 받아 중첩된 부모 Key 경로를 누적한 텍스트로 최종 변환합니다.

## 주요 기능

### 1. HTML 테이블 파싱

HTML 문자열에서 첫 번째 `<table>`을 찾아 파싱합니다.

테이블 구조에 따라 자동으로 다음 시나리오 중 하나를 선택합니다.

1. `<thead>`가 있는 일반 테이블
2. `<thead>`는 없지만 `<th>`가 있는 key-value 테이블
3. `<thead>`와 `<th>`가 모두 없는 `<td>` 기반 key-value 테이블

### 2. `rowspan`, `colspan` 처리

HTML 테이블의 병합 셀을 실제 시각적 테이블 구조처럼 펼쳐서 처리합니다.

예를 들어 `rowspan="3"`인 셀은 아래 행들에도 동일한 값이 반복되도록 확장되며, `colspan` 역시 여러 컬럼에 동일한 값이 채워지도록 처리됩니다.

이를 통해 원본 HTML의 시각적 의미를 최대한 보존한 상태로 데이터를 추출할 수 있습니다.

### 3. 다중 헤더 지원

`<thead>`가 존재하는 테이블의 경우, 여러 줄에 걸친 헤더를 분석하여 최종 컬럼명을 생성합니다.

예를 들어 다음과 같은 구조가 있을 때:

```html
<table>
  <thead>
    <tr>
      <th colspan="2">1학기</th>
    </tr>
    <tr>
      <th>교과목번호</th>
      <th>교과목명</th>
    </tr>
  </thead>
</table>
```

내부적으로 다음과 같은 헤더 구조로 변환됩니다.

```text
1학기.교과목번호
1학기.교과목명
```

### 4. key-value 테이블 처리

`<thead>`가 없고 `<th>`가 있는 테이블은 `<th>`를 key로, `<td>`를 value로 매핑합니다.

```html
<table>
  <tr>
    <th>학과</th>
    <td>컴퓨터공학과</td>
  </tr>
  <tr>
    <th>학년</th>
    <td>3학년</td>
  </tr>
</table>
```

최종 텍스트 출력 예시는 다음과 같습니다.

```text
학과: 컴퓨터공학과

학년: 3학년
```

### 5. `<td>` 기반 key-value 테이블 처리

`<thead>`와 `<th>`가 모두 없는 테이블은 `<td>`를 2개씩 묶어 key-value 쌍으로 처리합니다.

```html
<table>
  <tr>
    <td>이름</td>
    <td>홍길동</td>
    <td>학번</td>
    <td>20240001</td>
  </tr>
</table>
```

최종 텍스트 출력은 다음과 같습니다.

```text
이름: 홍길동
학번: 20240001
```

### 6. 중첩 테이블 재귀 처리

셀 내부에 또 다른 `<table>`이 존재하는 경우, 해당 테이블을 재귀적으로 파싱합니다.

중첩 테이블이 포함된 복잡한 HTML 구조에서도 내부 테이블 정보를 최대한 보존하여 후속 텍스트 변환이 가능하도록 처리합니다.

### 7. HTML 태그 정리

셀 내부의 불필요한 HTML 태그를 제거하고 텍스트를 정리합니다.

- `<br>` 태그는 줄바꿈으로 처리
- 나머지 태그는 unwrap 처리
- 연속 공백과 줄바꿈은 하나의 공백으로 정규화
- 앞뒤 공백 정리

이를 통해 후처리하기 쉬운 깔끔한 문자열을 얻을 수 있습니다.

### 8. JSON 문자열을 멀티라인 텍스트로 변환

`json_to_multiline_text()`는 JSON 문자열을 사람이 읽기 쉬운 텍스트 형식으로 변환합니다.

딕셔너리는 `key: value` 형태로 출력하며, 중첩 객체는 부모 Key를 누적한 `parent.child: value` 경로와 들여쓰기를 함께 적용합니다.

여러 JSON 문서가 연속되어 있는 경우에도 순차적으로 파싱하며, 문서 사이에는 빈 줄을 추가합니다.

## 사용 예시

### 기본 사용

```python
import json

html = """
<table>
  <tr>
    <td>이름</td>
    <td>홍길동</td>
    <td>학번</td>
    <td>20240001</td>
  </tr>
</table>
"""

parsed_data = process_html_table_be(html)

json_str = json.dumps(parsed_data, ensure_ascii=False)

text = json_to_multiline_text(json_str)

print(text)
```

출력:

```text
이름: 홍길동
학번: 20240001
```

## `<thead>`가 있는 테이블 예시

```python
import json

html = """
<table>
  <thead>
    <tr>
      <th>교과목번호</th>
      <th>교과목명</th>
      <th>학점</th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <td>CS101</td>
      <td>프로그래밍기초</td>
      <td>3</td>
    </tr>
  </tbody>
</table>
"""

parsed_data = process_html_table_be(html)
json_str = json.dumps(parsed_data, ensure_ascii=False)
text = json_to_multiline_text(json_str)

print(text)
```

출력:

```text
교과목번호:  CS101 
교과목명:  프로그래밍기초 
학점:  3
```

> 참고: 현재 `process_html_table_be()`의 일반 테이블 처리에서는 셀 텍스트 앞뒤 공백이 보존될 수 있습니다.

## `<th>` 기반 key-value 테이블 예시

```python
import json

html = """
<table>
  <tr>
    <th>학과</th>
    <td>컴퓨터공학과</td>
  </tr>
  <tr>
    <th>학년</th>
    <td>3학년</td>
  </tr>
</table>
"""

parsed_data = process_html_table_be(html)
json_str = json.dumps(parsed_data, ensure_ascii=False)
text = json_to_multiline_text(json_str)

print(text)
```

출력:

```text
학과:  컴퓨터공학과 

학년:  3학년
```

## 핵심 함수

### `process_html_table_be(html: str) -> list`

HTML 문자열에서 첫 번째 `<table>`을 찾아 파싱합니다.

이 함수는 최종 텍스트를 직접 반환하지 않고, 텍스트 변환에 사용할 Python `list` / `dict` 기반 중간 구조를 반환합니다.

반환된 중간 구조는 `json.dumps(..., ensure_ascii=False)`를 통해 JSON 문자열로 직렬화한 뒤, `json_to_multiline_text()`에 전달하여 최종 텍스트로 변환합니다.

### `json_to_multiline_text(json_str: str) -> str`

JSON 문자열을 사람이 읽기 쉬운 멀티라인 텍스트로 변환합니다.

- 딕셔너리: `key: value` 형태로 출력
- 리스트: 각 항목을 순차적으로 출력
- 중첩 객체: 부모 Key 경로 누적 및 들여쓰기 적용
- 여러 JSON 문서: 문서 사이에 빈 줄 추가

### `process_cell_spans(cell: Tag) -> tuple[int, int]`

셀의 `rowspan`, `colspan` 값을 안전하게 파싱합니다.

값이 없거나 파싱에 실패하면 기본값 `(1, 1)`을 반환합니다.

### `clean_html_except_li_br(cell: Tag) -> str`

셀 내부 HTML에서 불필요한 태그를 제거하고 텍스트를 정리합니다.

현재 구현에서는 `<br>`을 공백으로 변환하고, 나머지 태그는 unwrap 처리합니다.

### `process_cell(cell: Tag)`

셀 내부 텍스트와 중첩 테이블을 함께 처리합니다.

중첩 테이블이 있는 경우 `process_html_table_be()`를 재귀적으로 호출하여 내부 테이블 구조를 보존합니다.

### `get_header_structure(thead: Tag, table: Tag) -> list[str]`

`<thead>` 구조를 분석하여 최종 컬럼명을 생성합니다.

여러 줄 헤더와 `rowspan`, `colspan`을 고려하여 `"상위헤더.하위헤더"` 형태의 컬럼명을 만듭니다.

## 활용 사례

이 코드는 다음과 같은 상황에서 유용합니다.

- 웹 크롤링 후 HTML 테이블 텍스트화
- 대학 강의계획서, 교육과정표, 행정 문서 테이블 파싱
- 공공기관 웹페이지의 복잡한 표 구조 추출
- LLM 입력용 테이블 텍스트 전처리
- HTML 기반 문서를 텍스트 데이터셋으로 변환
- 중첩 테이블이 포함된 웹 문서 구조 분석
- `rowspan`, `colspan`이 많은 비정형 테이블 정규화
- key-value 형태의 HTML 정보 테이블 추출

## 특징

- BeautifulSoup 기반의 직관적인 HTML 파싱
- `rowspan`, `colspan`을 반영한 시각적 테이블 재구성
- 중첩 테이블 재귀 처리
- 일반 테이블과 key-value 테이블 모두 지원
- 중복 key 자동 처리
- JSON 문자열 기반 멀티라인 텍스트 변환 지원
- 웹 크롤링 결과를 LLM 입력용 텍스트로 변환하기 적합
- 예외 상황에서도 기본값을 사용해 안정적으로 동작

## Requirements

```bash
pip install beautifulsoup4
```

## 권장 사용 방식

최종 텍스트 출력을 얻기 위해서는 다음 흐름을 권장합니다.

```python
import json

parsed_data = process_html_table_be(html)
json_str = json.dumps(parsed_data, ensure_ascii=False)
text = json_to_multiline_text(json_str)
```

출력 결과를 파일로 저장하려면 다음과 같이 사용할 수 있습니다.

```python
with open("output.txt", "w", encoding="utf-8") as f:
    f.write(text)
```

## 주의 사항

- `process_html_table_be()`는 JSON 문자열을 직접 반환하지 않습니다.
- `process_html_table_be()`의 반환값은 텍스트 변환을 위한 Python 중간 구조입니다.
- 최종 텍스트 출력은 `json_to_multiline_text()`를 통해 생성됩니다.
- 현재 구현은 HTML 문자열 내 첫 번째 `<table>`을 대상으로 처리합니다.
- 텍스트 정규화는 공백을 일부 정리하며, 원본 HTML의 바이트 단위 무손실 복원을 보장하지 않습니다.

## License

### CCL - Custom Closed License

본 프로젝트는 현재 **임시 사용금지 라이선스** 상태입니다.

작성자의 명시적인 사전 허가 없이 본 저장소의 코드, 문서, 구조, 아이디어, 예제 및 파생물을 복사, 수정, 배포, 재배포, 상업적 이용, 비상업적 이용, 재라이선싱, 공개 게시, 패키징, 서비스 내 통합, 학습 데이터 사용 등에 활용할 수 없습니다.

현재 라이선스는 임시 정책이며, 추후 정식 라이선스로 변경될 수 있습니다.

### 금지 사항

다음 행위는 작성자의 사전 서면 허가 없이 금지됩니다.

- 코드의 전체 또는 일부 복사
- 코드의 수정 및 재배포
- 상업적 서비스 또는 제품에 포함
- 비상업적 프로젝트에 포함
- 패키지, 라이브러리, API, SaaS 등에 통합
- 문서, 예제, 함수 구조, 처리 로직의 무단 사용
- 본 프로젝트를 기반으로 한 파생 저작물 작성
- AI 학습 데이터, 벤치마크, 데이터셋, 코드 생성 모델 학습에 사용

### 허용 사항

다음 행위는 허용됩니다.

- 저장소 열람
- 개인적인 코드 리뷰
- 작성자에게 사용 허가 문의
- 이슈 또는 개선 제안 제출

### Permission

사용을 원하는 경우 작성자에게 별도로 문의해야 합니다.

작성자의 명시적인 허가를 받은 경우에만, 허가 범위 내에서 사용할 수 있습니다.
