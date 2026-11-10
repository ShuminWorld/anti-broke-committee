# 모바일 비공개 접속

대시보드는 개발 PC의 WSL2에서 실행한다. PC·WSL·Docker 서비스가 실행 중이어야 한다. 모바일에는 Tailscale 앱을 설치하고 PC와 같은 계정의 tailnet에 연결한다.

## 최초 계정 연결

WSL에 Tailscale 1.104.5 공식 정적 패키지를 체크섬 검증 후 설치했다. tailscaled systemd 서비스를 활성화했다. 로그인 정보와 인증 상태는 저장소 밖 /var/lib/tailscale에 저장한다.

```bash
sudo tailscale up --accept-dns=false
```

출력되는 링크를 본인 브라우저에서 열고 기기 등록을 승인한다. 로그인 링크는 만료될 수 있으므로 필요하면 명령을 다시 실행한다. 비밀번호나 인증키를 채팅 또는 저장소에 입력할 필요가 없다.

## 웹 연결

```bash
sudo bash scripts/mobile-access.sh
```

Serve의 HTTPS 사용을 처음 활성화할 때 관리 페이지의 추가 설정 링크가 표시될 수 있다. 해당 계정에서 설정을 마친 뒤 같은 명령을 다시 실행한다. 출력되는 https://...ts.net 주소를 휴대폰 브라우저에서 연다. 휴대폰 Tailscale이 연결되어 있어야 한다. tailnet의 다른 승인 기기 접근 범위는 Tailscale 접근 정책에서 관리한다.

API도 웹의 동일 출처 경로를 이용하므로 8000번 포트의 별도 외부 연결이 필요하지 않다. DB 포트는 호스트에 게시하지 않는다.

## 상태·종료

```bash
sudo tailscale status
sudo tailscale serve status
sudo tailscale serve --https=443 off
```

마지막 명령은 이 노드의 HTTPS 웹 공유를 종료한다. 다른 Serve 구성을 사용하는 경우 먼저 status로 범위를 확인한다.

## 검증 범위

로컬 HTTP와 모바일 크기의 브라우저 검증은 실제 휴대폰의 tailnet 접속과 별개다. 사용자 계정 인증 및 휴대폰 접속 확인 전에는 원격 접속을 완료로 보고하지 않는다.

[공식 설치 안내](https://tailscale.com/docs/install/linux)와 [Serve 명령 문서](https://tailscale.com/docs/reference/tailscale-cli/serve)를 따른다.
