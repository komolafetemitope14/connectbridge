FROM rabbitmq:4.4.1@sha256:081a2fa04e33290157429b45fd6ec58ac4ed4007d7851fdc33d9d18f626699d7

# The upstream Docker entrypoint starts RabbitMQ directly. Pebble is not used.
RUN rm /usr/bin/pebble

USER 999:999
