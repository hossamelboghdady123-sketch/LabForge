pipeline {
    agent any

    options {
        timestamps()
        disableConcurrentBuilds()
        buildDiscarder(logRotator(numToKeepStr: '10'))
    }

    environment {
        CI = 'true'
    }

    stages {
        stage('Verify SCM Checkout') {
            steps {
                sh '''
                    set -eu

                    echo "===== GIT CHECKOUT ====="
                    git rev-parse --short=12 HEAD
                    git status --short

                    echo "===== REQUIRED FILES ====="
                    test -f applications/platform-api/app/main.py
                    test -f applications/provisioning-worker/worker.py
                    test -f applications/developer-portal/package-lock.json
                    test -f applications/platform-api/Dockerfile
                    test -f applications/provisioning-worker/Dockerfile
                    test -f applications/developer-portal/Dockerfile
                    test -f applications/developer-portal/nginx.conf
                '''
            }
        }

        stage('Python Setup') {
            steps {
                sh '''
                    set -eu

                    python3 -m venv .ci-venv
                    . .ci-venv/bin/activate

                    python -m pip install \
                      -r applications/platform-api/requirements.txt \
                      -r applications/provisioning-worker/requirements.txt

                    python --version
                    python -m pytest --version
                '''
            }
        }

        stage('API Tests') {
            steps {
                dir('applications/platform-api') {
                    sh '''
                        set -eu
                        . "$WORKSPACE/.ci-venv/bin/activate"

                        python -m pytest -q tests \
                          --junitxml="$WORKSPACE/reports-api-tests.xml"
                    '''
                }
            }
        }

        stage('Worker Tests') {
            steps {
                dir('applications/provisioning-worker') {
                    sh '''
                        set -eu
                        . "$WORKSPACE/.ci-venv/bin/activate"

                        python -m pytest -q tests \
                          --junitxml="$WORKSPACE/reports-worker-tests.xml"
                    '''
                }
            }
        }

        stage('Integration Tests') {
            steps {
                sh '''
                    set -eu
                    . "$WORKSPACE/.ci-venv/bin/activate"

                    export PYTHONPATH="$WORKSPACE/applications/platform-api:$WORKSPACE/applications/provisioning-worker"

                    python -m pytest -q tests/integration \
                      --junitxml="$WORKSPACE/reports-integration-tests.xml"
                '''
            }
        }

        stage('Frontend CI') {
            steps {
                dir('applications/developer-portal') {
                    sh '''
                        set -eu

                        npm ci --no-audit --no-fund
                        npm run lint
                        npm run build
                    '''
                }
            }
        }

        stage('Ansible Infrastructure Validation') {
            steps {
                sh '''
                    set -eu

                    echo "===== ANSIBLE INFRASTRUCTURE VALIDATION ====="

                    command -v ansible-playbook

                    ansible-playbook \
                      -i ansible/inventory/hosts.yml \
                      ansible/site.yml \
                      --syntax-check

                    ansible-playbook \
                      -i ansible/inventory/hosts.yml \
                      ansible/site.yml
                '''
            }
        }

        stage('Docker Image Build') {
            steps {
                sh '''
                    set -eu

                    SHORT_SHA=$(git rev-parse --short=12 HEAD)

                    echo "Building Docker images for commit: $SHORT_SHA"

                    docker build \
                      -t "labforge-platform-api:$SHORT_SHA" \
                      -t "labforge-platform-api:ci" \
                      applications/platform-api

                    docker build \
                      -f applications/provisioning-worker/Dockerfile \
                      -t "labforge-provisioning-worker:$SHORT_SHA" \
                      -t "labforge-provisioning-worker:ci" \
                      .

                    docker build \
                      -t "labforge-developer-portal:$SHORT_SHA" \
                      -t "labforge-developer-portal:ci" \
                      applications/developer-portal

                    echo "===== BUILT IMAGES ====="
                    docker image ls | grep labforge
                '''
            }

        }

        stage('Worker Reliability Integration') {
            steps {
                sh '''
                    set -eu

                    SHORT_SHA=$(git rev-parse --short=12 HEAD)
                    WORKER_IMAGE="labforge-provisioning-worker:$SHORT_SHA"

                    SUFFIX="${BUILD_NUMBER:-manual}"
                    NETWORK_NAME="labforge-ci-worker-net-$SUFFIX"
                    PG_NAME="labforge-ci-worker-pg-$SUFFIX"
                    WORKER_NAME="labforge-ci-worker-$SUFFIX"

                    DB_NAME="labforge_worker_ci"
                    DB_USER="labforge_ci"
                    DB_PASSWORD="labforge_ci_test_only"

                    cleanup() {
                        echo "Cleaning up isolated Worker CI resources..."
                        docker rm -f "$WORKER_NAME" >/dev/null 2>&1 || true
                        docker rm -f "$PG_NAME" >/dev/null 2>&1 || true
                        docker network rm "$NETWORK_NAME" >/dev/null 2>&1 || true
                    }

                    trap cleanup EXIT

                    echo "===== WORKER RELIABILITY TEST ====="

                    docker network create "$NETWORK_NAME"

                    docker run -d \
                      --name "$PG_NAME" \
                      --network "$NETWORK_NAME" \
                      --network-alias postgres \
                      -e POSTGRES_DB="$DB_NAME" \
                      -e POSTGRES_USER="$DB_USER" \
                      -e POSTGRES_PASSWORD="$DB_PASSWORD" \
                      --health-cmd="pg_isready -U $DB_USER -d $DB_NAME" \
                      --health-interval=2s \
                      --health-timeout=3s \
                      --health-retries=30 \
                      postgres:16

                    echo "Waiting for PostgreSQL..."

                    READY=0

                    for i in $(seq 1 45); do
                        HEALTH=$(docker inspect \
                          --format='{{.State.Health.Status}}' "$PG_NAME")

                        if [ "$HEALTH" = "healthy" ]; then
                            READY=1
                            break
                        fi

                        sleep 2
                    done

                    test "$READY" -eq 1

                    DATABASE_URL="postgresql://$DB_USER:$DB_PASSWORD@postgres:5432/$DB_NAME"

                    echo "===== INITIALIZING DATABASE ====="

                    docker run --rm \
                      --network "$NETWORK_NAME" \
                      -e DATABASE_URL="$DATABASE_URL" \
                      "$WORKER_IMAGE" \
                      python -c 'from app.database import Base, engine; from app import models; Base.metadata.create_all(bind=engine)'

                    seed_job() {
                        ENV_ID="$1"
                        JOB_ID="$2"
                        ENV_NAME="$3"

                        docker exec "$PG_NAME" \
                          psql -v ON_ERROR_STOP=1 \
                          -U "$DB_USER" -d "$DB_NAME" \
                          -c "
                            INSERT INTO environments
                            (id, name, environment_type, owner, status, created_at)
                            VALUES
                            ('$ENV_ID', '$ENV_NAME', 'development',
                             'jenkins-ci', 'requested', NOW());

                            INSERT INTO provisioning_jobs
                            (id, environment_id, status, attempts)
                            VALUES
                            ('$JOB_ID', '$ENV_ID', 'pending', 0);
                          "
                    }

                    wait_for_status() {
                        JOB_ID="$1"
                        EXPECTED_STATUS="$2"

                        for i in $(seq 1 90); do
                            STATUS=$(docker exec "$PG_NAME" \
                              psql -U "$DB_USER" -d "$DB_NAME" \
                              -tA -c "SELECT status FROM provisioning_jobs WHERE id='$JOB_ID';")

                            if [ "$STATUS" = "$EXPECTED_STATUS" ]; then
                                return 0
                            fi

                            if [ "$STATUS" = "failed" ] && [ "$EXPECTED_STATUS" != "failed" ]; then
                                break
                            fi

                            sleep 1
                        done

                        docker logs "$WORKER_NAME" || true
                        echo "Expected job status: $EXPECTED_STATUS"
                        echo "Actual job status: $STATUS"
                        return 1
                    }

                    echo "===== TEST 1: RETRY THEN SUCCESS ====="

                    docker run -d \
                      --name "$WORKER_NAME" \
                      --network "$NETWORK_NAME" \
                      -e DATABASE_URL="$DATABASE_URL" \
                      -e POLL_INTERVAL_SECONDS=1 \
                      -e SIMULATION_SECONDS=2 \
                      -e LEASE_DURATION_SECONDS=6 \
                      -e LEASE_RENEW_INTERVAL_SECONDS=2 \
                      -e MAX_ATTEMPTS=3 \
                      -e FAIL_UNTIL_ATTEMPT=1 \
                      "$WORKER_IMAGE"

                    seed_job \
                      "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa" \
                      "bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb" \
                      "jenkins-retry-test"

                    wait_for_status \
                      "bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb" \
                      "completed"

                    RESULT=$(docker exec "$PG_NAME" \
                      psql -U "$DB_USER" -d "$DB_NAME" \
                      -tA -c "
                        SELECT j.status || '|' || j.attempts || '|' ||
                               COALESCE(j.lease_owner, '') || '|' || e.status
                        FROM provisioning_jobs j
                        JOIN environments e ON e.id = j.environment_id
                        WHERE j.id = 'bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb';
                      ")

                    echo "Retry test result: $RESULT"
                    test "$RESULT" = "completed|2||ready"

                    echo "Retry test PASSED"

                    docker rm -f "$WORKER_NAME"

                    echo "===== TEST 2: PERMANENT FAILURE ====="

                    docker run -d \
                      --name "$WORKER_NAME" \
                      --network "$NETWORK_NAME" \
                      -e DATABASE_URL="$DATABASE_URL" \
                      -e POLL_INTERVAL_SECONDS=1 \
                      -e SIMULATION_SECONDS=2 \
                      -e LEASE_DURATION_SECONDS=6 \
                      -e LEASE_RENEW_INTERVAL_SECONDS=2 \
                      -e MAX_ATTEMPTS=3 \
                      -e FAIL_UNTIL_ATTEMPT=3 \
                      "$WORKER_IMAGE"

                    seed_job \
                      "cccccccc-cccc-4ccc-8ccc-cccccccccccc" \
                      "dddddddd-dddd-4ddd-8ddd-dddddddddddd" \
                      "jenkins-permanent-failure-test"

                    wait_for_status \
                      "dddddddd-dddd-4ddd-8ddd-dddddddddddd" \
                      "failed"

                    RESULT=$(docker exec "$PG_NAME" \
                      psql -U "$DB_USER" -d "$DB_NAME" \
                      -tA -c "
                        SELECT j.status || '|' || j.attempts || '|' ||
                               COALESCE(j.lease_owner, '') || '|' || e.status
                        FROM provisioning_jobs j
                        JOIN environments e ON e.id = j.environment_id
                        WHERE j.id = 'dddddddd-dddd-4ddd-8ddd-dddddddddddd';
                      ")

                    echo "Permanent failure result: $RESULT"
                    test "$RESULT" = "failed|3||failed"

                    echo "Permanent failure test PASSED"

                    echo "===== WORKER RELIABILITY TESTS PASSED ====="
                '''
            }
        }

        stage('GitOps Image Update') {
            steps {
                withCredentials([usernamePassword(
                    credentialsId: 'github-push-token',
                    usernameVariable: 'GITHUB_USERNAME',
                    passwordVariable: 'GITHUB_TOKEN'
                )]) {
                    sh(script: '''
                        set -eu
                        set +x

                        SHORT_SHA=$(git rev-parse --short=12 HEAD)
                        ARCHIVE="/var/lib/jenkins/workspace/LabForge-CI/labforge-images.tar"
                        ASKPASS="$WORKSPACE/.git-askpass.sh"

                        trap 'rm -f "$ASKPASS" "$ARCHIVE"' EXIT

                        docker save \
                          "labforge-platform-api:$SHORT_SHA" \
                          "labforge-provisioning-worker:$SHORT_SHA" \
                          "labforge-developer-portal:$SHORT_SHA" \
                          -o "$ARCHIVE"

                        sudo -n /usr/local/sbin/labforge-import-images

                        cat > "$ASKPASS" <<'ASKPASS_EOF'
#!/bin/sh
case "$1" in
  *Username*) printf '%s\n' "$GITHUB_USERNAME" ;;
  *Password*) printf '%s\n' "$GITHUB_TOKEN" ;;
  *) exit 1 ;;
esac
ASKPASS_EOF
                        chmod 700 "$ASKPASS"

                        git config user.name "Jenkins CI"
                        git config user.email "jenkins@localhost"

                        git fetch origin main
                        if git ls-remote --exit-code --heads origin gitops >/dev/null 2>&1; then
                            git fetch origin gitops
                            git checkout -B gitops origin/gitops
                            git merge --no-edit origin/main
                        else
                            git checkout -B gitops origin/main
                        fi

                        python3 - "$SHORT_SHA" <<'PYTHON_EOF'
import sys
from pathlib import Path

tag = sys.argv[1]
path = Path("helm/labforge/values.yaml")
lines = path.read_text().splitlines()

for image in ("api", "worker", "frontend"):
    found = False
    for i, line in enumerate(lines):
        if line.strip() == image + ":":
            parent_indent = len(line) - len(line.lstrip())
            for j in range(i + 1, len(lines)):
                current = lines[j]
                if not current.strip():
                    continue
                indent = len(current) - len(current.lstrip())
                if indent <= parent_indent:
                    break
                if current.strip().startswith("tag:"):
                    lines[j] = current[:indent] + "tag: " + tag
                    found = True
                    break
            break
    if not found:
        raise SystemExit("Could not find tag for " + image)

path.write_text(chr(10).join(lines) + chr(10))
print("Updated all three image tags to " + tag)
PYTHON_EOF

                        git add helm/labforge/values.yaml
                        if ! git diff --cached --quiet; then
                            git commit -m "Update LabForge images to $SHORT_SHA"
                            GIT_ASKPASS="$ASKPASS" GIT_TERMINAL_PROMPT=0 git push origin HEAD:refs/heads/gitops
                        else
                            echo "No Helm values changes."
                        fi
                    ''')
                }
            }
        }
    }

    post {
        always {
            junit(
                testResults: 'reports-*.xml',
                allowEmptyResults: true
            )

            archiveArtifacts(
                artifacts: 'applications/developer-portal/dist/**',
                allowEmptyArchive: true,
                fingerprint: true
            )
        }

        success {
            echo 'LabForge CI Pipeline completed successfully.'
        }

        failure {
            echo 'LabForge CI Pipeline failed. Check the stage logs.'
        }
    }
}
