class Catraca:

    def __init__(self, id: int, nome: str, campus: str):
        self.id = id
        self.nome = nome
        self.campus = campus

    @staticmethod
    def from_tuple(dados: tuple) -> "Catraca":
        return Catraca(
            id=dados[0],
            nome=dados[1],
            campus=dados[2]
        )

    @staticmethod
    def to_tuple(catraca: "Catraca") -> tuple:
        return (
            catraca.id,
            catraca.nome,
            catraca.campus
        )

    @staticmethod
    def from_dict(dados: dict) -> "Catraca":
        return Catraca(
            id=dados.get("id"),
            nome=dados["nome"],
            campus=dados["campus"]
        )

    @staticmethod
    def to_dict(catraca: "Catraca") -> dict:
        return {
            "id": catraca.id,
            "nome": catraca.nome,
            "campus": catraca.campus
        }