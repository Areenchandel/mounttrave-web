{{- define "podSecurity" -}}
automountServiceAccountToken: false
securityContext: { runAsNonRoot: true, runAsUser: 10001, runAsGroup: 10001, seccompProfile: { type: RuntimeDefault } }
{{- end }}
{{- define "containerSecurity" -}}
securityContext: { allowPrivilegeEscalation: false, readOnlyRootFilesystem: true, capabilities: { drop: [ALL] } }
{{- end }}
{{- define "appEnv" -}}
envFrom:
  - secretRef: { name: mounttrave-db }
env:
  - { name: ENVIRONMENT, value: kubernetes-lab }
  - { name: QUEUE_URL, value: postgres }
  - { name: GIT_COMMIT, value: {{ .Values.release.image | splitList "sha-" | last | quote }} }
{{- end }}
