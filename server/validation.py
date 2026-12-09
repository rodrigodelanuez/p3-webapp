from rdkit import Chem


class InvalidSMILESError(ValueError):
    pass


def validate_smiles(smiles: str) -> None:
    smiles = smiles.strip()
    if not smiles:
        raise InvalidSMILESError("SMILES cannot be empty")
    if Chem.MolFromSmiles(smiles) is None:
        raise InvalidSMILESError(f"could not parse SMILES: {smiles!r}")
