# PostgreSQL 백업과 복구

Linux 호스트의 systemd 타이머가 매일 03:15 KST에 백업을 실행한다. 종료 중에 놓친 일정은 호스트가 다시 시작되면 실행한다. 서비스는 Compose의 `db`에서 PostgreSQL custom-format 덤프를 만들고, 준비된 별도 저장 위치에 복제한다. 복제본의 SHA-256을 확인한 뒤 원본 DB와 같은 이미지로 네트워크가 분리된 임시 PostgreSQL을 시작해 전체 덤프를 단일 트랜잭션으로 복원한다. 검증이 성공한 후에만 각 저장소의 보존 정책을 적용한다.

## 운영 서버 설정

Docker Compose v2, Python 3.11 이상, systemd가 필요하다. 서버 관리자는 두 저장소의 접근 권한과 암호화를 설정하고 복제본 경로에는 별도 디스크나 원격 파일시스템을 마운트한다. 기본 설정은 원본과 다른 파일시스템 장치에 있는 기존 디렉터리를 요구한다. 덤프에는 보고서·수집 이력 등 운영 데이터가 포함되므로 각 저장 위치에는 운영자만 접근하도록 한다.

```bash
sudo install -d -m 0755 /etc/abc /var/lib/abc-ops
sudo install -m 0600 infra/backup/backup.conf.example /etc/abc/backup.conf
sudoedit /etc/abc/backup.conf
sudo install -m 0644 infra/backup/abc-backup.{service,timer} /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl start abc-backup.service
sudo systemctl enable --now abc-backup.timer
systemctl list-timers abc-backup.timer
```

`ABC_PROJECT_DIR`에는 Compose 프로젝트의 절대경로를 지정한다. `ABC_BACKUP_PRIMARY_DIR`와 `ABC_BACKUP_REPLICA_DIR`는 프로젝트·상태 디렉터리 밖의 전용 절대경로를 사용한다. 복제 대상 안에는 ABC 전용 디렉터리를 먼저 생성한다. 호스트 설정의 `ABC_BACKUP_STATE_DIR`를 변경하면 API를 시작하는 Compose 설정에도 같은 경로를 지정한다. 상태 디렉터리는 API 사용자에게 읽기·탐색 권한을 부여한다. 기본값은 `/var/lib/abc-ops`이고 상태 파일에는 시각, 진행 상태와 고정 오류 코드만 기록된다.

날짜 경계는 UTC이며 당일 재실행은 기존 날짜의 덤프를 검증한다. 기본적으로 최신 일별 7개와 서로 다른 ISO 주별 4개, 월별 6개를 유지한다. 같은 일자가 여러 기준을 충족하면 하나의 덤프만 보관한다. 각 보존 수는 `ABC_BACKUP_KEEP_DAILY`, `ABC_BACKUP_KEEP_WEEKLY`, `ABC_BACKUP_KEEP_MONTHLY`로 조정한다. 백업 작업이 겹치면 실행 중인 작업이 완료하도록 둔다.

## 복원

검증용 복원은 임시 컨테이너와 데이터 볼륨을 종료 시 정리한다. 수동 복구는 데스크톱이나 Linux 운영 서버의 해당 Compose 프로젝트에서 실행한다.

```bash
python3 scripts/restore.py /mnt/abc-backups/abc/abc-YYYY-MM-DD --verify
python3 scripts/restore.py /mnt/abc-backups/abc/abc-YYYY-MM-DD --new-db abc_restore_review
```

두 번째 명령은 비어 있는 새 DB를 생성해 전체 복원한다. 기존 DB 이름을 입력하면 중단한다. 덤프에는 애플리케이션 DB의 스키마와 데이터가 포함된다. 서버 역할, 소유권, 접근 권한, 호스트 설정, 외부 비밀키는 각 배포 환경의 별도 복구 절차가 필요하다. 복구된 DB의 자료를 확인한 후 서비스를 점검 모드로 전환하고 Compose의 DB 연결 대상을 변경한다.

## 장애 확인

운영 대시보드에서 마지막 성공·실패 시간과 실패 단계를 확인한다. `journalctl -u abc-backup.service -n 60`에는 작업 실패 여부와 Telegram 통보 성공 여부가 남는다. 실패 알림은 활성화된 봇의 등록된 개인 수신자에게만 시도한다. DB나 worker가 중단된 경우 및 Telegram 통신 장애 시에는 통보가 실패할 수 있으므로 서비스 기록과 운영 상태를 확인한다. `BACKUP_REPLICA` 오류가 발생하면 복제 대상의 마운트와 공간을 확인한다. 손상된 날짜의 복제본은 별도 보관 위치로 이동하고 서비스를 다시 시작하면 검증된 원본을 복제한다. 검증이 완료되기 전에는 이전 백업을 정리하지 않는다.

## 격리 검증

`bash scripts/test-m7-backup.sh`는 전용 Compose 프로젝트와 임시 디렉터리에서 한국어 행과 시퀀스를 포함한 DB를 백업하고 별도 DB로 복구한다. 동일 날짜 재실행, 기존 DB 이름 충돌, 복제본 손상, 실패 상태 기록, 보존 기간, 등록된 수신자에 대한 모의 Telegram 통보를 확인한다. 같은 장치 사용을 허용하는 `ABC_BACKUP_ALLOW_SAME_DEVICE=true` 설정은 이 로컬 검증에서 사용한다.
