{
  description = "investec-mcp: an MCP server for the Investec Banking API";

  # Built from uv.lock with uv2nix, so Nix gets exactly the versions uv tested:
  # nixpkgs' own `mcp` lags behind the 2.x SDK this server needs. Every locked
  # dependency ships a wheel, so nothing is compiled.
  inputs = {
    nixpkgs.url = "github:NixOS/nixpkgs/nixos-26.05";
    pyproject-nix = {
      url = "github:pyproject-nix/pyproject.nix";
      inputs.nixpkgs.follows = "nixpkgs";
    };
    uv2nix = {
      url = "github:pyproject-nix/uv2nix";
      inputs.pyproject-nix.follows = "pyproject-nix";
      inputs.nixpkgs.follows = "nixpkgs";
    };
    pyproject-build-systems = {
      url = "github:pyproject-nix/build-system-pkgs";
      inputs.pyproject-nix.follows = "pyproject-nix";
      inputs.uv2nix.follows = "uv2nix";
      inputs.nixpkgs.follows = "nixpkgs";
    };
  };

  outputs = { nixpkgs, pyproject-nix, uv2nix, pyproject-build-systems, ... }:
    let
      inherit (nixpkgs) lib;
      forAllSystems = lib.genAttrs [ "aarch64-linux" "x86_64-linux" "aarch64-darwin" ];

      workspace = uv2nix.lib.workspace.loadWorkspace { workspaceRoot = ./.; };
      overlay = workspace.mkPyprojectOverlay { sourcePreference = "wheel"; };

      pythonSet = pkgs:
        (pkgs.callPackage pyproject-nix.build.packages { python = pkgs.python313; }).overrideScope
          (lib.composeManyExtensions [ pyproject-build-systems.overlays.wheel overlay ]);
    in
    {
      packages = forAllSystems (system:
        let
          pkgs = nixpkgs.legacyPackages.${system};
          # The project is virtual (no build system): the venv holds only its
          # dependencies, and the modules under src/ run as a script.
          venv = (pythonSet pkgs).mkVirtualEnv "investec-mcp-env" workspace.deps.default;
        in
        {
          default = pkgs.writeShellApplication {
            name = "investec-mcp";
            text = ''exec ${venv}/bin/python ${./src}/main.py "$@"'';
          };
        });
    };
}
