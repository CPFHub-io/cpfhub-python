"""Usage: CPFHUB_API_KEY=your_key python examples/simple_lookup.py 12345678909"""

import os
import sys

from cpfhub import CPFHub, CPFHubError, NotFoundError

client = CPFHub(api_key=os.environ["CPFHUB_API_KEY"])
cpf = sys.argv[1] if len(sys.argv) > 1 else "12345678909"

try:
    person = client.lookup(cpf)  # 1 credit if found
    print(f"Name: {person.name}")
    print(f"Gender: {person.gender}")
    print(f"Birth date: {person.birth_date}")
except NotFoundError:
    print("CPF not found (not billed)")
except CPFHubError as e:
    print(f"Error {e.status}: {e.message}")
