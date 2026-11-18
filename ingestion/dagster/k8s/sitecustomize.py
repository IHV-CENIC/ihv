"""Install the scoped Nautilus service-account CA compatibility adapter."""

from k8s.runtime.k8s_service_account import install_urllib3_service_account_ssl_context


install_urllib3_service_account_ssl_context()
