# JKfree 패키지투어 유튜브 시리즈

패키지 여행상품 일정을 미리 따라가 보는 유튜브 시리즈의 작업 저장소입니다.
대본, 스타일 가이드, 장면 구성표, 영상 자동 편집 스크립트를 한곳에 모아 매 편 같은 방식으로 만듭니다.

## 폴더 구조

```
docs/                     시리즈 공통 규칙
  패키지투어_스타일가이드.md   영상 형식, 장면 인터벌, 역사·인문 비중, 자막 규칙
episodes/                 편별 대본과 장면표
  china/계림양삭/          완성된 편 (원고, 프롬프트, 장면목록, 자막, 업로드 정보)
  china/곤명리장/          완성된 편 (최종 v3 자막·업로드 정보, 대화형 샘플 원고 포함)
  china/장가계/            완성된 편 (v2 원고·구성표·자막·업로드 정보)
  europe/동유럽9일/        제작 중인 편 (대본·장면 구성안)
templates/
  scenes_template.csv     자동 편집용 장면표 양식
scripts/
  build_video.py          장면표대로 이미지·클립·내레이션·자막을 mp4로 합치는 스크립트
```

이미지, 영상 클립, 음성, 음악 같은 큰 파일은 저장소에 올리지 않습니다 (`.gitignore`).
그 파일들은 PC의 작업 폴더(예: `D:\00유럽패키지투어시리즈\동유럽9일`)에 두고, 저장소에는 글과 장면표, 스크립트만 둡니다.

## 한 편 만드는 순서

1. `episodes/<지역>/<편이름>/` 에 대본·장면 구성안을 씁니다 (`docs/패키지투어_스타일가이드.md` 기준).
2. 장면마다 이미지(ChatGPT), 영상 클립(ElevenLabs), 내레이션(ElevenLabs), 배경음악(Suno)을 만들어 PC 작업 폴더에 넣습니다.
   - `images/scene01.png`, `flow/scene01.mp4`, `narration/scene01.mp3`, `music/bgm.mp3` 처럼 장면 번호로 이름을 맞춥니다.
3. `templates/scenes_template.csv` 를 작업 폴더에 `scenes.csv` 로 복사해 장면 순서대로 채웁니다.
4. 스크립트를 돌립니다.

## 자동 편집 스크립트 사용법

필요한 것: Python 3.9 이상, [ffmpeg](https://ffmpeg.org/download.html) (PATH에 추가).

```bat
python scripts\build_video.py D:\00유럽패키지투어시리즈\동유럽9일\scenes.csv --bgm music\bgm.mp3
```

- 결과: 작업 폴더의 `output\scenes.mp4` 와 `output\scenes.srt` (유튜브 자막 업로드용)
- `--burn-subs` 를 붙이면 자막을 영상에 직접 입힙니다 (글꼴 기본값: 맑은 고딕).
- `--only 1-5` 로 앞 5개 장면만 빠르게 미리 볼 수 있습니다.
- `--bgm-volume 0.12` 로 배경음악 크기를 조절합니다.

### scenes.csv 열 설명

| 열 | 뜻 |
| --- | --- |
| id | 장면 번호 |
| duration | 장면 길이(초). 비우면 내레이션 길이 + pause |
| source | 화면 파일 (이미지면 천천히 움직이는 효과, 영상이면 길이에 맞춰 반복) |
| narration | 내레이션 음성 파일. 비워도 됨 |
| subtitle | 하단 자막. `\|` 로 나누면 장면 안에서 차례로 바뀜 |
| pause | 내레이션 뒤 쉬는 시간(초), 기본 1.5 |
| motion | zoomin(기본) / zoomout / left / right / none |
