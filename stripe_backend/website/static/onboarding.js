
const fetchClientSecret = async () => {
  // Fetch the AccountSession client secret
  const response = await fetch("/onboarding/account_session", {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      'X-User-Id': `{{ user_id }}`,
      'Authorization': `Bearer {{auth_token}}`,
          },
  });
  if (!response.ok) {
    // Handle errors on the client side here
    const { error } = await response.json();
    console.error("An error occurred: ", error);
    document.querySelector("#error").removeAttribute("hidden");
    return undefined;
  } else {
    const { client_secret: clientSecret } = await response.json();
    document.querySelector("#error").setAttribute("hidden", "");
    return clientSecret;
  }
};

window.StripeConnect = window.StripeConnect || {};
StripeConnect.onLoad = () => {
  const stripeConnectInstance = StripeConnect.init({
    // This is your test publishable API key.
    publishableKey:
      "pk_test_51MWdP1FUkJiYBuKVe9c6cFFAF3xN8mTw1FUM42tUw1suzLEvFf4F0ELtlzOriSKgyshIcYLIIYAu76tVkWZUPnsF00ajEsAnt0",
    fetchClientSecret: fetchClientSecret,
  });

  const payments = stripeConnectInstance.create("payments");
  document.body.appendChild(payments);
};
console.log("Stripe Connect Onboarding script loaded with user_id: {{ user_id }}");
