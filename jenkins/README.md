# Jenkins

Run after `scripts/kind_up.sh`.

```bash
docker build -t ideas-jenkins jenkins
docker run -d --name jenkins --network kind -p 8090:8080 -u root \
  -v jenkins_home:/var/jenkins_home -v /var/run/docker.sock:/var/run/docker.sock ideas-jenkins
docker exec jenkins cat /var/jenkins_home/secrets/initialAdminPassword
```

1. Open http://localhost:8090 and finish the setup.
2. `kind get kubeconfig --name ideas --internal > kubeconfig`, add it as a **Secret file**
   credential with id `kubeconfig`, then delete the local file. Never commit it.
3. New item, Pipeline, "Pipeline script from SCM", this repository, `Jenkinsfile`.
   A private repository also needs a GitHub token credential.

This container runs as root with the Docker socket, so keep it on your own machine.
For a failing run to screenshot, push a branch with a broken Dockerfile and build that branch.
