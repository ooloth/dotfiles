# Add tool-specific environment variables, aliases and completions to zsh environment

# Source the shell.zsh of every feature and tool (excluding @new and @archive)
shell_config_files
for file in $reply; do
  source "$file"
done

###################################
# LEGACY: ONE-OFF VARIABLES SETUP #
###################################

# gRPC
# export GRPC_PYTHON_BUILD_SYSTEM_OPENSSL=1
# export GRPC_PYTHON_BUILD_SYSTEM_ZLIB=1

# NPM
export NPM_CONFIG_USERCONFIG=${HOME}/.config/npm/.npmrc

# OpenSSL
if have brew; then
  export PATH="/opt/homebrew/opt/openssl@3/bin:${PATH}"
  export CPPFLAGS="-I/opt/homebrew/opt/openssl@3/include"
  export LDFLAGS="-L/opt/homebrew/opt/openssl@3/lib"
  export PKG_CONFIG_PATH="/opt/homebrew/opt/openssl@3/lib/pkgconfig"
fi

# Python
export VIRTUAL_ENV_PROMPT='' # avoid extra (venv) prompt prefix

if is_work; then
  # Configome
  export CONFIGOME_ENV=dev

  # Griphook
  # TODO: still need this?
  # source "${HOME}/.griphook/env"

  # Kafka
  # Get the latest version of librdkafka installed by Homebrew
  librdkafka_version=$(printf '%s\n' /opt/homebrew/Cellar/librdkafka/*(/:t) | sort -V | tail -n 1)
  export C_INCLUDE_PATH="/opt/homebrew/Cellar/librdkafka/$librdkafka_version/include"
  export LIBRARY_PATH="/opt/homebrew/Cellar/librdkafka/$librdkafka_version/lib"

  # Netskope: the exports from IT's env.sh, cloned at ~/.config/netskope/env.sh, copied rather than
  # sourced, so compare this with that file's latest version now and then. Its
  # `gcloud config set core/custom_ca_certs_file` in every new shell rewrites gcloud's config file
  # with no lock (properties_file.PersistProperty in the SDK), so shells starting together can drop
  # core/account from it. gcloud reads CLOUDSDK_CORE_CUSTOM_CA_CERTS_FILE as that setting instead.
  # `auth` (features/auth) sets the account again when anything else drops it.
  export NETSKOPE_CA_BUNDLE="${HOME}/.config/netskope/nscacert_combined.pem"
  export CLOUDSDK_CORE_CUSTOM_CA_CERTS_FILE="$NETSKOPE_CA_BUNDLE"
  export REQUESTS_CA_BUNDLE="$NETSKOPE_CA_BUNDLE"
  export NODE_EXTRA_CA_CERTS="$NETSKOPE_CA_BUNDLE"
  export CURL_CA_BUNDLE="$NETSKOPE_CA_BUNDLE"
  export SSL_CERT_FILE="$NETSKOPE_CA_BUNDLE"
  export HEX_CACERTS_PATH="$NETSKOPE_CA_BUNDLE"
  export GRPC_DEFAULT_SSL_ROOTS_FILE_PATH="$NETSKOPE_CA_BUNDLE"

  # Roadie
  export ROADIE_BANNER=false
  export ROADIE_USE_UV=true
fi

#################################
# LEGACY: ONE-OFF ALIASES SETUP #
#################################

if is_work; then
  alias pom='griphook pomerium login' # generate a pomerium token that expires in 12 hours (so I can pass it in requests to internal services that require it)

  ru() { uv tool upgrade rxrx-roadie; }
  rl() { ru && uvx roadie lock "$@"; }
  rv() { ru && uvx roadie venv --output .venv "$@"; }
  rlc() { rl --clobber; }
  rvc() { rv --clobber }
fi

