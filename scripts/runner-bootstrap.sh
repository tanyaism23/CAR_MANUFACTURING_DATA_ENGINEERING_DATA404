#!/bin/bash
set -euo pipefail
exec >>/var/log/autopulse360-bootstrap.log 2>&1
systemctl enable --now amazon-ssm-agent
if [ ! -e /swapfile ]; then
 dd if=/dev/zero of=/swapfile bs=1M count=2048
 chmod 600 /swapfile
 mkswap /swapfile
 swapon /swapfile
 echo '/swapfile none swap sw 0 0' >> /etc/fstab
fi
dnf install -y java-17-amazon-corretto-headless python3.12 python3.12-pip unzip
mkdir -p /opt/autopulse360
cd /opt/autopulse360
python3.12 -m venv venv
venv/bin/pip install -U pip
export TMPDIR=/var/tmp/pulse-build
mkdir -p "$TMPDIR"
venv/bin/pip install pyspark==3.5.6 'streamlit>=1.40,<2' 'plotly>=5.24,<7' 'pandas>=2.2,<4' 'boto3>=1.40,<2' pytest duckdb
for lib in iceberg-spark-runtime-3.5_2.12 iceberg-aws-bundle; do
 curl --retry 4 -fsSL "https://repo.maven.apache.org/maven2/org/apache/iceberg/$lib/1.7.1/$lib-1.7.1.jar" -o "$lib.jar"
done
sha256sum -c <<'CHECK'
5d7c0baf877ee4296c4f98425165484404af4227fb487f1847a3cb1a577dfc3b  iceberg-aws-bundle.jar
cdf7357865d8d91764e0f147a2d76bc3e1e2b8792ddc0d3be329b3d34aaf218c  iceberg-spark-runtime-3.5_2.12.jar
CHECK
touch ready
