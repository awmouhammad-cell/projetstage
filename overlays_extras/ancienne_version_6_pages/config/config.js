/*
 * Configuration des overlays JustStream.
 *
 * Ce fichier est chargé par chaque overlay et par preview.html.
 * Toutes les valeurs peuvent aussi être remplacées pour UNE source OBS par un
 * paramètre d'URL (voir README) : ex. intervenant.html?api=http://10.1.1.94/...
 */
window.JUSTSTREAM_OVERLAY_CONFIG = {
  /*
   * Adresse de l'API overlay (lecture seule).
   * - Chemin relatif (défaut) : l'API est servie par le même serveur que les
   *   overlays, ce qui est le cas si vous copiez tout le dossier sur le Raspberry Pi.
   *   Il est résolu par rapport à la page : overlays/xxx.html -> ../api/overlay.php
   * - Adresse complète : "http://10.1.1.94/juststream_overlays/api/overlay.php"
   *   (obligatoire si les pages sont ouvertes depuis un fichier local du PC OBS).
   */
  apiUrl: "../api/overlay.php",

  /* Intervalle entre deux lectures de l'API (ms). Une seule requête à la fois. */
  pollMs: 750,
  /* Délai maximum d'une requête avant abandon (ms). */
  timeoutMs: 2500,
  /* Délai maximum entre deux tentatives quand le serveur ne répond plus (ms). */
  maxRetryMs: 5000,

  animation: {
    /* Durée de disparition avant un changement de texte (ms) : doit être >= --js-out du CSS. */
    outMs: 300,
    /* Rejouer l'animation d'entrée quand OBS réaffiche la source. */
    replayOnObsShow: true
  },

  /* Couleur d'accent selon le thème de la scène (clé = valeur de "themes" dans le JSON). */
  themeAccents: {
    red: "#DC2626",
    blue: "#3B82F6"
  },
  /* Appliquer automatiquement le thème de la scène (si elle est connue). */
  applyTheme: true,

  intervenant: {
    /* Afficher le nom en majuscules. */
    uppercase: true,
    /* Deuxième ligne (fonction, titre…). Vide = ligne masquée. Paramètre d'URL : ?fonction= */
    role: ""
  },

  sujet: {
    /*
     * Origine du texte du bandeau Sujet :
     *  "auto"  : nom de la scène DÉDUITE de la vue courante (voir README) ;
     *  "off"   : bandeau vide tant qu'aucun texte n'est fourni par l'URL.
     * Dans tous les cas, ?texte=... (texte fixe) et ?scene=N (scène n° N de la
     * phase courante) sont prioritaires.
     */
    mode: "auto",
    /* Étiquette rouge à gauche du bandeau ("" pour la masquer). Paramètre : ?label= */
    label: "Sujet"
  },

  media: {
    /* Étiquette bleue de la légende ("" pour la masquer). Paramètre : ?label= */
    label: "Média"
  },

  direct: {
    /* Texte de la boîte rouge. Paramètre : ?texte= */
    text: "Direct"
  },

  horloge: {
    /* Afficher les secondes (HH:MM:SS). Paramètre : ?secondes=1 */
    seconds: false,
    /* Faire clignoter le séparateur. Paramètre : ?clignote=1 */
    blink: false
  },

  logo: {
    /* Image PNG transparente à afficher (relative à overlays/). Paramètre : ?src= */
    src: "../assets/logo.png"
  }
};
