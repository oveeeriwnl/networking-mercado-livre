FROM alpine:3.22.1@sha256:4bcff63911fcb4448bd4fdacec207030997caf25e9bea4045fa6c8c44de311d1
ARG IKE_PACKAGE=strongswan
RUN case "$IKE_PACKAGE" in strongswan|libreswan) ;; *) exit 2 ;; esac \
    && apk add --no-cache "$IKE_PACKAGE" iproute2 iputils-ping tcpdump
CMD ["sleep", "infinity"]
