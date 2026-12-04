FROM docker.io/library/kong:3.9.5-ubuntu@sha256:68befe568d7fa6b97106cce18c619659529a065c6ae9d7717b77e906bf216e9e
USER root
RUN apt-get update && apt-get install -y --no-install-recommends --only-upgrade \
      bsdutils=1:2.39.3-9ubuntu6.7 libblkid1=2.39.3-9ubuntu6.7 \
      libmount1=2.39.3-9ubuntu6.7 libsmartcols1=2.39.3-9ubuntu6.7 \
      libuuid1=2.39.3-9ubuntu6.7 mount=2.39.3-9ubuntu6.7 \
      util-linux=2.39.3-9ubuntu6.7 && rm -rf /var/lib/apt/lists/*
USER 1000:1000
