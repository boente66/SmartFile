"""Templates editáveis usados na criação de padrões no SmartFile Studio."""


def initial_v2_jsonc() -> str:
    """Return the neutral, intentionally incomplete v2 draft template.

    The empty collections are deliberate: a new draft may be saved before it
    is complete, while validation/publication remains responsible for requiring
    fields, classification keys and code components.
    """
    return r'''{
  // Versão do contrato documental.
  "schema_version": 2,

  // Nome legível do padrão documental.
  "name": "Novo padrão",

  // Descrição editável do padrão.
  "description": "",

  // Versão publicada da definição documental.
  "version": 1,

  // Configuração de classificação documental.
  "classification": [],

  // Campos documentais configuráveis. Cada campo deve declarar key e type.
  "fields": [],

  // Composição do código documental.
  "code_definition": {
    // Separador entre os componentes.
    "separator": "_",

    // Caractere de escape.
    "escape": "\\",

    // Use "classification" uma vez e inclua aqui cada campo não classificatório.
    "parts": []
  }
}'''
