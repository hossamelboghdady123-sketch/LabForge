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
