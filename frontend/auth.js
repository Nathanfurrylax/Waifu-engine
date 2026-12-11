/* Supabase Auth */
const Auth = (() => {
  let client = null;
  let initError = null;

  const ready = (async () => {
    try {
      const response = await fetch("/public-config");

      if (!response.ok) {
        throw new Error("Configuration publique indisponible.");
      }

      const config = await response.json();

      if (config.auth_mode !== "supabase") {
        throw new Error("Le serveur n'est pas configuré en mode Supabase.");
      }

      if (!config.supabase_url || !config.supabase_anon_key) {
        throw new Error("Clé publique Supabase manquante dans Vercel.");
      }

      if (!window.supabase?.createClient) {
        throw new Error("La bibliothèque Supabase n'a pas chargé.");
      }

      client = window.supabase.createClient(
        config.supabase_url,
        config.supabase_anon_key,
        {
          auth: {
            persistSession: true,
            autoRefreshToken: true,
            detectSessionInUrl: true
          }
        }
      );

      return client;

    } catch (error) {
      initError = error;
      throw error;
    }
  })();

  return {
    ready,

    async signIn() {
      const supabase = await ready;

      const { error } = await supabase.auth.signInWithOAuth({
        provider: "discord",
        options: {
          redirectTo: window.location.origin
        }
      });

      if (error) throw error;
    },

    async signOut() {
      const supabase = await ready;
      const { error } = await supabase.auth.signOut();

      if (error) throw error;
    },

    async getAccessToken() {
      const supabase = await ready;
      const { data, error } = await supabase.auth.getSession();

      if (error) throw error;

      return data.session?.access_token || null;
    },

    async getUser() {
      const supabase = await ready;
      const { data, error } = await supabase.auth.getSession();

      if (error) throw error;

      return data.session?.user || null;
    },

    onChange(callback) {
      ready
        .then(supabase => {
          supabase.auth.onAuthStateChange((_event, session) => {
            callback(session?.user || null);
          });
        })
        .catch(error => {
          callback(null, error || initError);
        });
    }
  };
})();

window.Auth = Auth;
