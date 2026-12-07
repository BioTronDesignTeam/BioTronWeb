module github.com/BioTronDesignTeam/BioTronWeb/go/authclient

go 1.27.4

require (
	github.com/BioTronDesignTeam/BioTronWeb/go/logclient v0.0.0
	github.com/golang-jwt/jwt/v5 v5.4.0
)

replace github.com/BioTronDesignTeam/BioTronWeb/go/logclient => ../logclient
