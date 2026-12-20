#!/bin/bash
# Script wrapper pour exécuter le nettoyage en mode automatique

cd /home/dd/immich-app

# Exécute le script de nettoyage avec les réponses automatiques
echo "y" | ./delete_duplicates_from_scan.sh
