{
  description = "OSCI-Betrieb Operations Lab devShell (DRV Bund / DSRV interview demo)";

  inputs = {
    nixpkgs.url = "github:NixOS/nixpkgs/nixos-unstable";
  };

  outputs = { self, nixpkgs }:
    let
      supportedSystems = [ "x86_64-linux" "aarch64-linux" ];
      forAllSystems = nixpkgs.lib.genAttrs supportedSystems;
    in
    {
      devShells = forAllSystems (system:
        let
          pkgs = nixpkgs.legacyPackages.${system};
          pythonEnv = pkgs.python3.withPackages (ps: with ps; [
            fastapi
            uvicorn
            psycopg
            psycopg-binary
            cryptography
            prometheus-client
            pydantic
            httpx
            pytest
            pyyaml
          ]);
        in
        {
          default = pkgs.mkShell {
            name = "osci-ops-lab";
            packages = with pkgs; [
              pythonEnv
              ruff
              git
              jq
              curl
              openssl
              shellcheck
              docker-compose
              kubectl
              kubernetes-helm
              kustomize
              opentofu
              ansible
              yamllint
              postgresql_16
            ];
            shellHook = ''
              echo "Loaded osci-ops-lab devShell."
              echo "Quick start: ./scripts/start.sh | Validate: ./scripts/validate.sh"
            '';
          };
        });
    };
}
