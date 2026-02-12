#!/bin/bash
set -e

echo "Building Backend Image..."
docker build -t urumi/medusa-backend:latest ./images/backend

echo "Building Storefront Image..."
docker build -t urumi/medusa-storefront:latest ./images/storefront

echo "Loading Images into Kind Cluster..."
kind load docker-image urumi/medusa-backend:latest --name urumi-cluster
kind load docker-image urumi/medusa-storefront:latest --name urumi-cluster

echo "Done!"
