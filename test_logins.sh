#!/bin/bash

echo "Testing login for all user roles..."
echo ""

users=(
  "student@test.com"
  "teacher@test.com"
  "parent@test.com"
  "tutor@test.com"
  "admin@test.com"
)

for user in "${users[@]}"; do
  response=$(curl -s -X POST http://127.0.0.1:8000/api/auth/login/ \
    -H "Content-Type: application/json" \
    -d "{\"email\":\"$user\",\"password\":\"TestPass123\"}")

  success=$(echo "$response" | grep -o '"success":true')
  role=$(echo "$response" | grep -o '"role":"[^"]*"' | head -1 | cut -d'"' -f4)

  if [ -n "$success" ]; then
    echo "✓ $user - Role: $role"
  else
    echo "✗ $user - Failed"
    echo "  Response: $response"
  fi
done

echo ""
echo "All backend login tests completed!"
