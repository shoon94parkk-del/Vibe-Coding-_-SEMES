# PC 설치 없이 브라우저에서 실습하기

GitHub Codespaces의 클라우드 컴퓨터에서 대시보드·가상 장비·수집기를 함께 실행한다.
내 PC에는 프로젝트나 Python을 설치하지 않아도 된다.

## 처음 시작

1. [SEMES 브라우저 실습 열기](https://codespaces.new/shoon94parkk-del/Vibe-Coding-_-SEMES?quickstart=1)를 누른다.
2. GitHub에 로그인한 뒤 **Create codespace**를 누른다. 머신을 선택할 수 있으면 **2-core**로 시작한다.
3. 환경 준비와 패키지 설치가 끝날 때까지 기다린다. 최초 생성에는 몇 분이 걸릴 수 있다.
4. 자동으로 열린 대시보드에서 **실습 시작**을 누른다.

이 링크는 Codespace를 생성하거나 다시 여는 화면이다. 이미 실행 중인 대시보드의 고정 주소는 아니다.
대시보드가 자동으로 열리지 않으면 Codespaces의 아래쪽 **PORTS** 탭에서 **8501** 행의
지구본 아이콘 **Open in Browser**를 누른다. 브라우저에서 팝업을 차단했을 때도 이 방법을 사용한다.

## 대시보드에서 하는 일

| 화면 | 할 수 있는 일 |
|---|---|
| 실시간 모니터 | 실습 시작, 장비 상태·수치·차트·알람 보기 |
| 실습 제어 | 장비 모드 변경, 정상 복구, 수집 중지·재개, 전체 종료 |
| 진단 퀴즈 | 가상 기록을 보고 원인 추리, 힌트·정답·해설 확인 |
| 검사·로그 | 전체 기능 검사, 실행 기록 확인 |

로봇 연결 끊김을 연습하려면 **실습 시작 → 실습 제어 → 로봇 → 연결 끊김 → 모드 적용**을 누른다.
모니터에서 결과를 확인한 뒤 **모두 정상으로**를 눌러 복구한다.
퀴즈는 실습 시작 전에도 풀 수 있다. 자세한 버튼 설명은 [대시보드 안내](DASHBOARD_GUIDE.md)를 참고한다.

화면에는 가상 장비 데이터가 표시된다. 사용자 PC의 실제 장비나 장비 제어망에 연결하는 구성이 아니다.

## 마칠 때와 다음에 다시 시작할 때

1. 대시보드에서 **전체 종료**를 눌러 장비와 수집기를 멈춘다.
2. 왼쪽 **클라우드 중지 화면 열기** 또는 [Codespaces 목록](https://github.com/codespaces)을 연다.
3. 해당 Codespace 오른쪽 **⋯ → Stop codespace**를 누른다.

**대시보드 종료**는 장비·수집기·화면 프로그램을 종료하지만 클라우드 컴퓨터는 중지하지 않는다.
**브라우저 탭 닫기**도 Codespace 중지를 대신하지 않는다.
GitHub의 **Stop codespace**를 사용해야 클라우드 컴퓨터가 중지된다.
다음에는 시작 링크에서 **Resume this codespace**를 누르면 대시보드가 자동으로 다시 실행된다.
이미 사용 중인 Codespace에서 대시보드만 종료했다면 Codespaces 편집기 페이지를 새로고침해 다시 연결하거나,
Codespace를 중지한 뒤 재개한다.

중지 후에도 저장된 기록과 파일은 같은 Codespace에 남는다. 삭제하면 그 안의 미저장 작업과 수집 기록이 사라지므로,
보관할 기록은 먼저 대시보드에서 CSV로 저장한다. 수집 DB·로그는 GitHub에 자동 업로드되지 않는다.

## 사용량

GitHub 개인 계정에는 무료 Codespaces 사용량이 제공된다. 현재 남은 양은 각 계정에서 확인해야 한다.
실행 시간과 저장 공간을 별도로 계산하며, 중지한 Codespace도 삭제하기 전까지 저장 공간을 사용한다.
무료 한도를 넘긴 뒤의 이용 가능 여부와 요금은 결제 수단·예산 설정에 따라 달라진다.

## 준비 과정에서 막혔을 때

| 상황 | 해결 순서 |
|---|---|
| GitHub 로그인 화면이 나옴 | 자신의 GitHub 계정으로 로그인하고 시작 링크를 다시 연다. |
| 대시보드가 자동으로 열리지 않음 | **PORTS → 8501 → Open in Browser**를 누른다. |
| 설치 실패 알림 | 생성 로그의 오류를 확인한다. 네트워크 문제라면 Codespace를 중지·재개해도 설치가 재실행되지 않으므로 **Rebuild Container**를 사용한다. |
| 대시보드에 연결할 수 없음 | 환경 준비 완료를 확인한 뒤 Codespaces 페이지를 새로고침해 다시 연결한다. 계속 실패하면 생성/시작 로그를 확인한다. |
| Codespaces 사용량 소진 알림 | GitHub의 현재 사용량을 확인한다. 유료 사용 설정을 바꾸기 전에 비용을 확인한다. |
| 이전에 만든 환경에 자동 실행이 없음 | 저장소 최신 내용을 반영한 뒤 **Rebuild Container**를 실행한다. |

## 구성과 확인 범위

- 루트의 `.devcontainer/devcontainer.json`이 Python 3.12 환경을 지정한다.
- 최초 생성 시 `semes-fab/requirements.txt`를 설치한다.
- 시작·재접속 시 `.devcontainer/start_dashboard.py`가 대시보드를 백그라운드로 실행하고 응답을 확인한다.
- 시작 요청이 겹쳐도 잠금으로 중복 실행을 방지한다. 이미 정상 응답 중인 서버는 재사용한다.
- 브라우저에는 **8501**만 전달한다. 장비의 **5001·5002·5003**은 클라우드 내부에서 사용한다.
- 포트는 GitHub Codespaces의 기본 **Private** 설정으로 유지한다. 공개로 변경할 필요가 없다.
- 클라우드 환경의 표시 시각은 한국 시간으로 설정한다.

Linux / Python 3.12.16에서 전체 검사 **291 passed in 18.58s**를 확인했다.
실제 Streamlit 서버를 이 스크립트로 켜서 HTTP 응답, 반복 실행 시 같은 서버 재사용,
종료 후 8501 포트 해제를 확인했다. 공백이 포함된 경로와 다른 작업 폴더에서도 실행했다.
상세 기록: [codespaces_validation.json](../results/codespaces_validation.json).

실제 GitHub 계정의 Codespace 생성, 이미지 내려받기, 포트 전달 주소 접속 여부는
이 로컬 검증에 포함하지 않았으며 클라우드 인스턴스에서 별도로 확인해야 한다.

## 공식 문서

- [Codespace 생성·재개 링크](https://docs.github.com/en/codespaces/setting-up-your-project-for-codespaces/setting-up-your-repository/facilitating-quick-creation-and-resumption-of-codespaces)
- [포트 전달](https://docs.github.com/en/codespaces/developing-in-a-codespace/forwarding-ports-in-your-codespace)
- [중지와 다시 시작](https://docs.github.com/en/codespaces/developing-in-a-codespace/stopping-and-starting-a-codespace)
- [사용량과 비용](https://docs.github.com/en/billing/concepts/product-billing/github-codespaces)
- [Codespaces 보안과 기본 비공개 포트](https://docs.github.com/en/codespaces/reference/security-in-github-codespaces)
