FROM ubuntu:24.04

ENV DEBIAN_FRONTEND=noninteractive \
    PATH="/usr/games:${PATH}"

RUN apt-get update && \
    apt-get install -y --no-install-recommends \
        fortune-mod \
        cowsay \
        netcat-openbsd && \
    rm -rf /var/lib/apt/lists/*

RUN groupadd --gid 10001 wisecow && \
    useradd --uid 10001 --gid 10001 --create-home --shell /usr/sbin/nologin wisecow

WORKDIR /app

COPY --chown=wisecow:wisecow wisecow.sh /app/wisecow.sh
RUN chmod +x /app/wisecow.sh && \
    chown -R wisecow:wisecow /app

USER wisecow

EXPOSE 4499

CMD ["./wisecow.sh"]
