set -e

devpi-server --init

devpi-server --start --host 0.0.0.0 --port 3141
sleep 5

devpi use http://localhost:3141
devpi login root --password=''
devpi user -m root password=acoolpasswordtochange
devpi login root --password=acoolpasswordtochange
devpi index -c root/secure bases=root/pypi

devpi-server --stop
devpi-server --host 0.0.0.0 --port 3141
