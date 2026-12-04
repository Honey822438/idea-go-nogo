pipeline {
  agent any
  triggers {
    pollSCM('H/2 * * * *')          // a webhook cannot reach Jenkins on a laptop
    cron('H 2 * * *')               // nightly evaluation
  }
  options { disableConcurrentBuilds() }
  stages {
    stage('Tag')    { steps { script { env.TAG = env.GIT_COMMIT.take(7) } } }
    stage('Build')  { steps { sh 'bash scripts/build_images.sh $TAG' } }
    stage('Push')   { steps { sh 'bash scripts/push_images.sh $TAG' } }
    stage('Deploy') {
      steps { withCredentials([file(credentialsId: 'kubeconfig', variable: 'KUBECONFIG')]) {
        sh 'bash scripts/deploy.sh $TAG'
      } }
    }
    stage('Smoke') {
      steps { withCredentials([file(credentialsId: 'kubeconfig', variable: 'KUBECONFIG')]) {
        sh '''
          if ! BASE=${SMOKE_BASE:-http://ideas-control-plane} bash scripts/smoke_test.sh; then
            for name in verdict critic agentops tools kb analyst validators ideation orchestrator scouts gateway ui; do
              kubectl -n idea-validator rollout undo deployment/$name || true
            done
            exit 1
          fi
        '''
      } }
    }
    stage('Nightly evaluation') {
      when { triggeredBy 'TimerTrigger' }
      steps { withCredentials([file(credentialsId: 'kubeconfig', variable: 'KUBECONFIG')]) {
        // fails until the evaluation job exists: a missing evaluation must not look green
        sh 'kubectl apply -f k8s/eval-job.yaml && bash scripts/check_eval.sh'
      } }
    }
  }
  post { failure { echo 'Pipeline failed, nothing promoted' } }
}
