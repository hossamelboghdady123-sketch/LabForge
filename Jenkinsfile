pipeline {
    agent any

    options {
        timestamps()
        disableConcurrentBuilds()
        buildDiscarder(logRotator(numToKeepStr: '10'))
    }

    environment {
        CI = 'true'
        PROJECT_SOURCE = '/home/hossam/labforge-platform'
    }

    stages {
        stage('Prepare Source') {
            steps {
                sh '''
                    set -eu
                    mkdir -p source reports

                    rsync -a --delete \
                      --exclude='.git/' \
                      --exclude='.env' \
                      --exclude='.env.*' \
                      --exclude='**/venv/' \
                      --exclude='**/.venv/' \
                      --exclude='**/node_modules/' \
                      --exclude='**/.pytest_cache/' \
                      --exclude='**/__pycache__/' \
                      --exclude='*.backup*' \
                      --exclude='*.before_operations' \
                      --exclude='dist/' \
                      "$PROJECT_SOURCE/" "$WORKSPACE/source/"

                    test -f source/applications/platform-api/app/main.py
                    test -f source/applications/provisioning-worker/worker.py
                    test -f source/applications/developer-portal/package-lock.json
                '''
            }
        }

        stage('Python Setup') {
            steps {
                dir('source') {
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
        }

        stage('API Tests') {
            steps {
                dir('source') {
                    sh '''
                        set -eu
                        . .ci-venv/bin/activate
                        cd applications/platform-api

                        python -m pytest -q tests \
                          --junitxml="$WORKSPACE/reports/api-tests.xml"
                    '''
                }
            }
        }

        stage('Worker Tests') {
            steps {
                dir('source') {
                    sh '''
                        set -eu
                        . .ci-venv/bin/activate
                        cd applications/provisioning-worker

                        python -m pytest -q tests \
                          --junitxml="$WORKSPACE/reports/worker-tests.xml"
                    '''
                }
            }
        }

        stage('Integration Tests') {
            steps {
                dir('source') {
                    sh '''
                        set -eu
                        . .ci-venv/bin/activate

                        export PYTHONPATH="$WORKSPACE/source/applications/platform-api:$WORKSPACE/source/applications/provisioning-worker"

                        python -m pytest -q tests/integration \
                          --junitxml=../reports/integration-tests.xml
                    '''
                }
            }
        }

        stage('Frontend CI') {
            steps {
                dir('source/applications/developer-portal') {
                    sh '''
                        set -eu
                        npm ci --no-audit --no-fund
                        npm run lint
                        npm run build
                    '''
                }
            }
        }
    }

    post {
        always {
            junit(
                testResults: 'reports/*.xml',
                allowEmptyResults: true
            )

            archiveArtifacts(
                artifacts: 'source/applications/developer-portal/dist/**',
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
