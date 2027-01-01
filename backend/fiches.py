"""Ce que chaque page de panne explique. Les contrôles proposés sont des exemples, à valider par les équipes."""

PANNES = {
    "TWF": {"nom": "Pièces en fin de vie", "zone": "Roue de la pompe",
            "explication": "Les pièces ont beaucoup tourné. Le modèle repère la fin de vie, pas l'instant exact de la casse : beaucoup d'alertes arrivent trop tôt.",
            "signes": ["Usure proche de 200 min ou plus"],
            "etapes": ["Mesurer l'usure de la roue", "Vérifier la pièce de rechange en stock", "Programmer le remplacement", "Remettre le compteur d'usure à zéro"]},
    "HDF": {"nom": "Chaleur mal évacuée", "zone": "Moteur et ventilateur",
            "explication": "Le moteur chauffe mais la chaleur ne part plus : l'écart avec l'air est trop petit et la pompe tourne trop lentement pour se refroidir.",
            "signes": ["Écart moteur − air sous 8,6 K", "et vitesse sous 1 380 tr/min"],
            "etapes": ["Vérifier que le ventilateur tourne", "Nettoyer les ailettes et les entrées d'air", "Mesurer la température du moteur", "Relever la vitesse après redémarrage"]},
    "PWF": {"nom": "Puissance hors plage", "zone": "Alimentation et variateur",
            "explication": "La puissance transmise par le moteur est trop faible ou trop forte pour un fonctionnement normal.",
            "signes": ["Puissance sous 3 500 W", "ou au-dessus de 9 000 W"],
            "etapes": ["Mesurer la tension et le courant", "Contrôler le variateur et ses réglages", "Vérifier les protections", "Comparer le couple et la vitesse aux valeurs habituelles"]},
    "OSF": {"nom": "Pièce usée en surcharge", "zone": "Arbre et roue",
            "explication": "Une pièce déjà usée doit forcer : le produit de l'usure par le couple dépasse la limite du type de pompe.",
            "signes": ["Fatigue (usure × couple) au-dessus de 11 000 pour le type L", "12 000 pour le type M, 13 000 pour le type H"],
            "etapes": ["Contrôler l'usure de la roue et de l'arbre", "Faire vérifier la densité de la pulpe", "Réduire la charge si possible", "Remplacer la pièce si l'usure est confirmée"]},
    "RNF": {"nom": "Cause externe", "zone": "Toute la pompe",
            "explication": "La cause vient de l'extérieur, un choc par exemple : aucune mesure ne l'annonce. Le modèle se trompe presque toujours sur cette classe.",
            "signes": ["Aucun signe fiable dans les mesures"],
            "etapes": ["Inspecter toute la pompe", "Chercher un bruit, une fuite ou une vibration", "Noter la cause trouvée, même si rien n'est anormal"]},
}
